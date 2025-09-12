"""
A Streamlit application to analyze the Open Interest (OI) of NIFTY options.

This application fetches OI data for NIFTY options from the Kite Connect API,
calculates the change in OI over various time intervals, and displays the data
in tables. The tables are color-coded to highlight significant changes in OI.
The data is refreshed automatically every 60 seconds using a meta refresh tag.
"""
import streamlit as st
from kiteconnect import KiteConnect
import pandas as pd
from niftystocks import NiftyStocks
import datetime
import pytz

st.title("Options OI Analyzer")

# Get API key and secret from user for Kite Connect API
api_key = st.text_input("API Key", type="password")
api_secret = st.text_input("API Secret", type="password")

if api_key and api_secret:
    kite = KiteConnect(api_key=api_key)

    # --- User Authentication Flow ---
    # Get request token if not already present in session state
    if 'request_token' not in st.session_state:
        st.write("Please login to Kite and get the request token.")
        login_url = kite.login_url()
        st.write(f"[Click here to login]({login_url})")
        request_token = st.text_input("Request Token")
        if request_token:
            st.session_state.request_token = request_token

    # Generate session if access token is not present
    if 'access_token' not in st.session_state and 'request_token' in st.session_state:
        try:
            data = kite.generate_session(st.session_state.request_token, api_secret=api_secret)
            st.session_state.access_token = data["access_token"]
            kite.set_access_token(st.session_state.access_token)
            st.success("Logged in successfully!")
        except Exception as e:
            st.error(f"Authentication failed: {e}")

    # --- Main Application Logic ---
    if 'access_token' in st.session_state:
        st.write("You are logged in.")

        ns = NiftyStocks()
        NIFTY_50_SYMBOL = "NIFTY 50"

        @st.cache_data
        def get_nfo_instruments(_kite):
            """Fetches and caches the list of NFO instruments."""
            return _kite.instruments("NFO")

        @st.cache_data
        def get_nse_instruments(_kite):
            """Fetches and caches the list of NSE instruments."""
            return _kite.instruments("NSE")

        def get_nifty50_stocks():
            """Gets the list of NIFTY 50 stocks using the niftystocks library."""
            return ns.get_nifty50()

        def get_atm_strike(kite):
            """Gets the At-The-Money (ATM) strike for NIFTY 50."""
            ltp = kite.ltp(f"NSE:{NIFTY_50_SYMBOL}")
            if ltp and f"NSE:{NIFTY_50_SYMBOL}" in ltp and 'last_price' in ltp[f"NSE:{NIFTY_50_SYMBOL}"]:
                nifty_price = ltp[f"NSE:{NIFTY_50_SYMBOL}"]['last_price']
                st.session_state.nifty_ltp = nifty_price
                # Round to the nearest 50 to get the ATM strike
                return round(nifty_price / 50) * 50
            return None

        def get_strikes(atm_strike):
            """Gets the list of strikes to track (ATM, 2 ITM, 2 OTM)."""
            if atm_strike:
                return [atm_strike - 100, atm_strike - 50, atm_strike, atm_strike + 50, atm_strike + 100]
            return []

        def style_oi_column(col):
            """Styles the OI table columns based on percentage change."""
            styles = []
            # Thresholds are based on the user's request
            thresholds = {
                '3 mins': 15, # Using the higher threshold for the 3-minute interval as per user's ambiguous request.
                '5 mins': 12,
                '15 mins': 30,
                '30 mins': 30,
                '3 hrs': 100
            }

            for val in col:
                color = 'white'
                try:
                    if isinstance(val, str) and '%' in val:
                        pct_change = float(val.split('%')[0])
                        if col.name in thresholds and abs(pct_change) >= thresholds[col.name]:
                            color = 'red'
                except (ValueError, IndexError):
                    pass # Ignore cells that don't contain percentage change
                styles.append(f'background-color: {color}')
            return styles



        def process_oi_data(historical_data):
            """Processes historical OI data to calculate changes over various time intervals."""
            df = pd.DataFrame(historical_data)
            df['date'] = pd.to_datetime(df['date'])
            df = df.set_index('date')

            tz = pytz.timezone('Asia/Kolkata')
            now = datetime.datetime.now(tz)

            current_oi = df['oi'].iloc[-1]

            def get_oi_at(t):
                """Gets the OI at a specific time using asof."""
                try:
                    return df.asof(t)['oi']
                except (KeyError, IndexError):
                    return None

            # Get OI at different time points in the past
            oi_3m_ago = get_oi_at(now - datetime.timedelta(minutes=3))
            oi_5m_ago = get_oi_at(now - datetime.timedelta(minutes=5))
            oi_15m_ago = get_oi_at(now - datetime.timedelta(minutes=15))
            oi_30m_ago = get_oi_at(now - datetime.timedelta(minutes=30))
            oi_3h_ago = get_oi_at(now - datetime.timedelta(hours=3))

            def calculate_change(current, old):
                """Calculates the absolute and percentage change."""
                if current is not None and old is not None and old != 0:
                    abs_change = current - old
                    pct_change = (abs_change / old) * 100
                    return f"{pct_change:.2f}% ({abs_change})"
                return "N/A"

            return {
                '3 mins': calculate_change(current_oi, oi_3m_ago),
                '5 mins': calculate_change(current_oi, oi_5m_ago),
                '15 mins': calculate_change(current_oi, oi_15m_ago),
                '30 mins': calculate_change(current_oi, oi_30m_ago),
                '3 hrs': calculate_change(current_oi, oi_3h_ago),
            }

        def get_oi_data(kite, nfo_instrument_map, strikes, expiry, option_type):
            """Fetches and processes OI data for a list of strikes."""
            data = []
            for strike in strikes:
                # Construct the tradingsymbol
                expiry_str = expiry.strftime('%y%b%d').upper()
                tradingsymbol = f"NIFTY{expiry_str}{strike}{option_type}"

                instrument = nfo_instrument_map.get(tradingsymbol)

                if instrument:
                    instrument_token = instrument['instrument_token']

                    to_date = datetime.datetime.now()
                    from_date = to_date - datetime.timedelta(hours=3, minutes=5) # Add a small buffer
                    hist_data = kite.historical_data(instrument_token, from_date, to_date, 'minute', oi=True)

                    if hist_data:
                        processed_data = process_oi_data(hist_data)
                        processed_data['strike'] = strike
                        data.append(processed_data)

            if data:
                df = pd.DataFrame(data)
                df = df.set_index('strike')
                return df
            return pd.DataFrame()

        def process_nifty_data(historical_data, current_price):
            """Processes historical NIFTY price data to calculate changes."""
            df = pd.DataFrame(historical_data)
            df['date'] = pd.to_datetime(df['date'])
            df = df.set_index('date')

            tz = pytz.timezone('Asia/Kolkata')
            now = datetime.datetime.now(tz)

            def get_price_at(t):
                """Gets the price at a specific time using asof."""
                try:
                    return df.asof(t)['close']
                except (KeyError, IndexError):
                    return None

            # Get price at different time points in the past
            price_3m_ago = get_price_at(now - datetime.timedelta(minutes=3))
            price_5m_ago = get_price_at(now - datetime.timedelta(minutes=5))
            price_15m_ago = get_price_at(now - datetime.timedelta(minutes=15))
            price_30m_ago = get_price_at(now - datetime.timedelta(minutes=30))
            price_3h_ago = get_price_at(now - datetime.timedelta(hours=3))

            def calculate_change(current, old):
                """Calculates the absolute and percentage change."""
                if current is not None and old is not None and old != 0:
                    abs_change = current - old
                    pct_change = (abs_change / old) * 100
                    return f"{pct_change:.2f}% ({abs_change:.2f})"
                return "N/A"

            return {
                'Current NIFTY Price': f"{current_price:.2f}",
                '3 mins': calculate_change(current_price, price_3m_ago),
                '5 mins': calculate_change(current_price, price_5m_ago),
                '15 mins': calculate_change(current_price, price_15m_ago),
                '30 mins': calculate_change(current_price, price_30m_ago),
                '3 hrs': calculate_change(current_price, price_3h_ago),
            }

        def get_nifty_data(kite, nse_instrument_map, current_price):
            """Fetches and processes NIFTY price data."""
            nifty_token = nse_instrument_map.get(NIFTY_50_SYMBOL)
            if nifty_token:
                to_date = datetime.datetime.now()
                from_date = to_date - datetime.timedelta(hours=3, minutes=5) # Add a small buffer
                historical_data = kite.historical_data(nifty_token, from_date, to_date, 'minute')

                if historical_data:
                    return process_nifty_data(historical_data, current_price)
            return {}

        # --- Streamlit UI ---
        st.markdown('<meta http-equiv="refresh" content="60">', unsafe_allow_html=True)

        nfo_instruments = get_nfo_instruments(kite)
        nse_instruments = get_nse_instruments(kite)

        nfo_instrument_map = {inst['tradingsymbol']: inst for inst in nfo_instruments}
        nse_instrument_map = {inst['tradingsymbol']: inst['instrument_token'] for inst in nse_instruments}

        expiry_date = st.date_input("Select expiry date", datetime.date.today())

        atm_strike = get_atm_strike(kite)
        strikes = get_strikes(atm_strike)

        st.write(f"NIFTY LTP: {st.session_state.get('nifty_ltp', 'N/A')}, ATM Strike: {atm_strike}")
        st.write(f"Strikes to track: {strikes}")


        if expiry_date and strikes:
            # Display Call Options table
            st.write("### Call Options")
            call_oi_data = get_oi_data(kite, nfo_instrument_map, strikes, expiry_date, "CE")
            if not call_oi_data.empty:
                st.dataframe(call_oi_data.style.apply(style_oi_column))

            # Display Put Options table
            st.write("### Put Options")
            put_oi_data = get_oi_data(kite, nfo_instrument_map, strikes, expiry_date, "PE")
            if not put_oi_data.empty:
                st.dataframe(put_oi_data.style.apply(style_oi_column))

            # Display NIFTY Price Change table
            st.write("### NIFTY Price Change")
            if 'nifty_ltp' in st.session_state:
                nifty_data = get_nifty_data(kite, nse_instrument_map, st.session_state.nifty_ltp)
                if nifty_data:
                    nifty_df = pd.DataFrame([nifty_data])
                    st.dataframe(nifty_df)

                st.info("Note: This page refreshes automatically every 60 seconds. The sound alert feature is not available in this version.")
