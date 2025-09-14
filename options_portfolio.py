import pandas as pd
import numpy as np
from py_vollib_vectorized import vectorized_black_scholes_greeks

class Portfolio:
    def __init__(self):
        self.legs = []

    def add_leg(self, strike, expiry, option_type, direction, iv, lots, lot_size=50):
        self.legs.append({
            'strike': strike,
            'expiry': expiry,
            'option_type': option_type.lower(),
            'direction': direction.lower(),
            'iv': iv,
            'lots': lots,
            'lot_size': lot_size
        })

    def load_from_csv(self, file):
        df = pd.read_csv(file)
        # Assuming csv columns are: strike,expiry,option_type,direction,iv,lots,lot_size
        for index, row in df.iterrows():
            self.add_leg(
                strike=row['strike'],
                expiry=row['expiry'],
                option_type=row['option_type'],
                direction=row['direction'],
                iv=row['iv'],
                lots=row['lots'],
                lot_size=row.get('lot_size', 50) # Default lot size if not in CSV
            )

    def calculate_greeks(self, spot_price, risk_free_rate):
        if not self.legs:
            return pd.DataFrame()

        df = pd.DataFrame(self.legs)

        # Prepare inputs for vectorized calculation
        S = spot_price
        K = df['strike'].values
        t = df['expiry'].values / 365.0
        r = risk_free_rate
        sigma = df['iv'].values
        flag = np.array([c[0] for c in df['option_type']])

        # Calculate greeks
        greeks = vectorized_black_scholes_greeks(flag, S, K, t, r, sigma, return_as='dict')

        df['delta'] = greeks['delta']
        df['gamma'] = greeks['gamma']
        df['theta'] = greeks['theta'] / 365 # Per day
        df['vega'] = greeks['vega'] / 100 # Per 1% change in IV

        # Adjust for direction (short/long) and quantity
        direction_multiplier = np.where(df['direction'] == 'short', -1, 1)
        quantity = df['lots'] * df['lot_size']

        df['delta'] = df['delta'] * quantity * direction_multiplier
        df['gamma'] = df['gamma'] * quantity * direction_multiplier
        df['theta'] = df['theta'] * quantity * direction_multiplier
        df['vega'] = df['vega'] * quantity * direction_multiplier

        return df

    def get_total_greeks(self, spot_price, risk_free_rate):
        greeks_df = self.calculate_greeks(spot_price, risk_free_rate)
        if greeks_df.empty:
            return {
                'delta': 0,
                'gamma': 0,
                'theta': 0,
                'vega': 0
            }

        return greeks_df[['delta', 'gamma', 'theta', 'vega']].sum().to_dict()

def run_rules_engine(total_greeks, positions_df):
    alerts = []

    # Rule: Portfolio Delta
    # From IMG-20250914-WA0039.jpg: Entry Range -10 to +10, Exit/Adjustment > +/-15
    # From IMG-20250914-WA0034.jpg: Portfolio Delta > |15| -> Breach
    if abs(total_greeks['delta']) > 15:
        alerts.append(f"🔴 **Delta Breach:** Portfolio Delta ({total_greeks['delta']:.2f}) has exceeded the +/-15 threshold. Immediate rebalancing is required.")
    elif abs(total_greeks['delta']) > 10:
        alerts.append(f"🟡 **Delta Warning:** Portfolio Delta ({total_greeks['delta']:.2f}) is outside the optimal -10 to +10 range. Consider adjusting.")

    # Rule: Portfolio Theta
    # From IMG-20250914-WA0036.jpg: Portfolio theta > 50 desirable
    # From IMG-20250914-WA0034.jpg: Portfolio Theta < 30 -> Drops
    if total_greeks['theta'] < 30 and total_greeks['theta'] > 0: # Assuming positive theta for sellers
        alerts.append(f"🟡 **Theta Warning:** Portfolio Theta ({total_greeks['theta']:.2f}) is below the desired level of 30. Premium decay is slowing.")

    # Rule: Portfolio Gamma
    # From IMG-20250914-WA0036.jpg: Stay within gamma range of -0.02 to +0.02 (This is likely per share, not total)
    # From IMG-20250914-WA0034.jpg: Portfolio Gamma > |0.05| -> Breach
    # Note: Gamma is tricky. The images seem to have conflicting or context-dependent rules.
    # I'll use the "Portfolio Gamma" rule from the Summary Table IMG-20250914-WA0034.jpg which is likely a raw value not scaled by portfolio size
    # Let's assume the table values are for a representative portfolio and scale them.
    # The example greeks are D:-4.8, Th:426, G:-0.034, V:-700. This suggests the Gamma is a raw value.
    if abs(total_greeks['gamma']) > 0.05:
         alerts.append(f"🔴 **Gamma Breach:** Portfolio Gamma ({total_greeks['gamma']:.4f}) has exceeded the +/-0.05 threshold. Risk of sharp moves on price change is high.")

    # Rule: Time-Based Exit
    # From IMG-20250914-WA0034.jpg: Always roll or close trades with less than 2-5 days to expiry
    if not positions_df.empty and positions_df['expiry'].min() < 5:
        expiring_legs = positions_df[positions_df['expiry'] <= 5]['strike'].count()
        alerts.append(f"🟡 **Expiry Warning:** {expiring_legs} position(s) are expiring in less than 5 days. Plan to roll or close to avoid gamma risk.")

    # Rule: Vega Risk
    # From IMG-20250914-WA0037.jpg: Vega Exposure -800 (Yellow Alert), -1000 (Red Alert)
    if total_greeks['vega'] < -1000:
        alerts.append(f"🔴 **Vega Red Alert:** Portfolio Vega ({total_greeks['vega']:.2f}) has breached -1000. The portfolio is extremely sensitive to IV drops. Add Vega hedges immediately.")
    elif total_greeks['vega'] < -800:
        alerts.append(f"🟡 **Vega Yellow Alert:** Portfolio Vega ({total_greeks['vega']:.2f}) is below -800. Monitor IV closely and consider reducing short vega exposure.")

    if not alerts:
        alerts.append("✅ **All Clear:** Portfolio is within acceptable risk parameters.")

    return alerts
