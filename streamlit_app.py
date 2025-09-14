import streamlit as st
import pandas as pd
from options_portfolio import Portfolio, run_rules_engine

st.set_page_config(layout="wide")

st.title("📈 Options Portfolio Analyzer")
st.write("This tool analyzes an options portfolio based on the provided strategy. You can input positions manually or upload a CSV file.")

# Initialize portfolio in session state
if 'portfolio' not in st.session_state:
    st.session_state.portfolio = Portfolio()

# --- Sidebar for Global Inputs ---
st.sidebar.header("Global Market Inputs")
spot_price = st.sidebar.number_input("NIFTY Spot Price", value=24700, help="Current market price of the underlying asset (NIFTY).")
risk_free_rate = st.sidebar.number_input("Risk-Free Rate (%)", value=7.0, help="Annual risk-free interest rate (e.g., from RBI bonds).") / 100

# --- Main Content Area ---
input_tab, upload_tab = st.tabs(["📝 Manual Input", "📄 CSV Upload"])

# --- Manual Input Tab ---
with input_tab:
    st.header("Add Option Leg Manually")
    with st.form("manual_add_form", clear_on_submit=True):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            strike = st.number_input("Strike Price", step=50, format="%d")
            option_type = st.selectbox("Option Type", ["Call", "Put"])
        with col2:
            expiry = st.number_input("Days to Expiry", min_value=1, step=1)
            direction = st.selectbox("Direction", ["Short", "Long"])
        with col3:
            iv = st.number_input("Implied Volatility (%)", min_value=0.1, step=0.1, value=20.0) / 100
            lots = st.number_input("Lots", min_value=1, step=1)
        with col4:
            lot_size = st.number_input("Lot Size", min_value=1, value=50)

        submitted = st.form_submit_button("Add Leg to Portfolio")
        if submitted:
            st.session_state.portfolio.add_leg(strike, expiry, option_type, direction, iv, lots, lot_size)
            st.success(f"Added {direction} {lots} lot(s) of {strike} {option_type} to the portfolio.")

# --- CSV Upload Tab ---
with upload_tab:
    st.header("Upload Portfolio from CSV")
    uploaded_file = st.file_uploader("Choose a CSV file", type="csv")
    if uploaded_file is not None:
        try:
            # Clear existing portfolio before loading new one
            st.session_state.portfolio = Portfolio()
            st.session_state.portfolio.load_from_csv(uploaded_file)
            st.success("CSV file loaded successfully. The portfolio has been updated.")
        except Exception as e:
            st.error(f"An error occurred while processing the CSV file: {e}")
    st.info("""
    **CSV Format Example:**
    Your CSV should have the following columns: `strike`, `expiry`, `option_type`, `direction`, `iv`, `lots`, `lot_size` (optional).

    | strike | expiry | option_type | direction | iv    | lots |
    |--------|--------|-------------|-----------|-------|------|
    | 24800  | 9      | call        | short     | 0.19  | 10   |
    | 24800  | 9      | put         | short     | 0.21  | 10   |
    """)

# --- Display Current Portfolio ---
st.header("Current Portfolio")
if st.session_state.portfolio.legs:
    portfolio_df = pd.DataFrame(st.session_state.portfolio.legs)
    st.dataframe(portfolio_df)

    if st.button("Clear Entire Portfolio"):
        st.session_state.portfolio = Portfolio()
        st.rerun()

else:
    st.write("The portfolio is currently empty. Add positions using the tabs above.")

# --- Analysis Section ---
st.header("🔬 Portfolio Analysis")
if st.session_state.portfolio.legs:
    if st.button("Calculate Greeks & Run Analysis"):
        with st.spinner('Calculating...'):
            # Calculate Greeks for each leg and total greeks
            greeks_df = st.session_state.portfolio.calculate_greeks(spot_price, risk_free_rate)
            total_greeks = st.session_state.portfolio.get_total_greeks(spot_price, risk_free_rate)

            st.subheader("Portfolio Greeks")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total Delta", f"{total_greeks['delta']:.2f}")
            col2.metric("Total Gamma", f"{total_greeks['gamma']:.4f}")
            col3.metric("Total Theta", f"{total_greeks['theta']:.2f}")
            col4.metric("Total Vega", f"{total_greeks['vega']:.2f}")

            st.subheader("Greeks per Position")
            st.dataframe(greeks_df[['strike', 'option_type', 'direction', 'lots', 'delta', 'gamma', 'theta', 'vega']].style.format({
                'delta': '{:.2f}', 'gamma': '{:.4f}', 'theta': '{:.2f}', 'vega': '{:.2f}'
            }))

            st.subheader("Analysis & Alerts")
            alerts = run_rules_engine(total_greeks, greeks_df)
            for alert in alerts:
                if "🔴" in alert or "Red" in alert:
                    st.error(alert)
                elif "🟡" in alert or "Warning" in alert:
                    st.warning(alert)
                else:
                    st.success(alert)
else:
    st.info("Add positions to the portfolio to run the analysis.")
