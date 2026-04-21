import streamlit as st
import pandas as pd
import io
from datetime import datetime
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(page_title="CSV Data Aggregator", page_icon="📊", layout="wide")

# Configuration constants
STAP_GROOTTE_OPHOGING = 0.1  # m
MINIMALE_BREEDTE_OPHOGING = 50.0  # m

# Initialize session state for dfs if they don't exist
if "df" not in st.session_state:
    st.session_state.df = None

if "input_data" not in st.session_state:
    # Initialize with an empty row or example row
    st.session_state.input_data = pd.DataFrame(
        [{"van": 0, "tot": 100, "dth": 0.5}], columns=["van", "tot", "dth"]
    )

# Custom CSS for a more premium look
st.markdown(
    """
    <style>
    .main {
        background-color: #f8f9fa;
    }
    .stButton>button {
        width: 100%;
        border-radius: 5px;
        height: 3em;
        background-color: #007bff;
        color: white;
    }
    .stForm {
        background-color: white;
        padding: 2rem;
        border-radius: 10px;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def get_data(uploaded_files):
    try:
        dfs = []
        # Note: progress bar and status text inside cached function will
        # only show on the first run (cache miss).
        progress_bar = st.progress(0)
        status_text = st.empty()

        for i, uploaded_file in enumerate(uploaded_files):
            progress = (i + 1) / len(uploaded_files)
            progress_bar.progress(progress)
            status_text.text(f"Processing {uploaded_file.name}...")

            df = pd.read_csv(uploaded_file)
            dfs.append(df)

        merged_df = pd.concat(dfs, ignore_index=True)
        # Sorting by "c" as requested, ensuring it returns the sorted DF
        merged_df = merged_df.sort_values(by=["c"])

        # Clear progress indicators after work is done
        progress_bar.empty()
        status_text.empty()

        return merged_df

    except Exception as e:
        st.error(f"An error occurred while processing the files: {e}")
        return None


st.title("📊 AGV Achtergrondzetting app")
st.markdown("Upload (meerdere) csv bestanden met achtergrondzetting.")

with st.form("upload_form", clear_on_submit=False):
    st.subheader("📁 Bestanden Uploaden")
    uploaded_files = st.file_uploader(
        "Choose CSV files",
        accept_multiple_files=True,
        type="csv",
        help="Select one or more CSV files with identical columns.",
    )
    submit_button = st.form_submit_button("📦 Upload bestanden")

if submit_button and uploaded_files:
    df = get_data(uploaded_files)
    if df is not None:
        st.session_state.df = df
        # Update the first row of input_data only upon new upload
        min_c = int(df["c"].min())
        max_c = int(df["c"].max())
        new_row = {"van": min_c, "tot": max_c, "dth": -1.28}
        st.session_state.input_data = pd.DataFrame([new_row])
        st.rerun()


# Display data if it exists in session state
if st.session_state.df is None:
    st.stop()


with st.form("trajectory_form", clear_on_submit=False):
    st.divider()
    st.subheader("📝 Handmatige Invoer")
    st.markdown(
        "Vul de tabel aan met trajecten (van/tot) en de bijbehorende dth-waarden."
    )

    # Data editor for the table inside the form
    # Note: Using the value from session state
    edited_df = st.data_editor(
        st.session_state.input_data,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "van": st.column_config.NumberColumn("Van (m)", format="%d", min_value=0),
            "tot": st.column_config.NumberColumn("Tot (m)", format="%d", min_value=0),
            "dth": st.column_config.NumberColumn("dth (m)", format="%.3f"),
        },
        key="data_editor",
    )

    execute_button = st.form_submit_button(
        "🚀 Start achtergrond zetting analyse en keuze"
    )


# Initialize analysis state
if "analysis_started" not in st.session_state:
    st.session_state.analysis_started = False

if execute_button:
    st.session_state.analysis_started = True
    st.session_state.input_data = edited_df

if st.session_state.analysis_started:
    st.success("Analyse gestart met de opgegeven dijktafelhoogtes!")

    df = st.session_state.df
    input_df = st.session_state.input_data

    # Prepare described data
    df_described = df.describe()

    # Columns to drop if they exist
    cols_to_drop = [
        "c",
        "x",
        "y",
        "z3_ref",
        "z4_ref",
        "z5_ref",
        "diff_34",
        "diff_45",
        "diff_35",
        "z34_std",
        "z35_std",
        "z45_std",
    ]
    existing_cols_to_drop = [c for c in cols_to_drop if c in df_described.columns]
    df_described.drop(existing_cols_to_drop, axis=1, inplace=True)

    # Rows to drop if they exist
    rows_to_drop = ["25%", "50%", "75%"]
    existing_rows_to_drop = [r for r in rows_to_drop if r in df_described.index]
    df_described.drop(existing_rows_to_drop, axis=0, inplace=True)

    st.subheader("📊 Beschrijvende Statistieken")
    st.dataframe(df_described)

    # Column selection in a new form
    st.divider()
    with st.form("selection_form", clear_on_submit=False):
        st.subheader("🎯 Kies Achtergrondzetting")
        available_cols = df_described.columns.tolist()

        selected_column = st.selectbox(
            "Selecteer de kolom die gebruikt moet worden voor de verdere berekening:",
            options=available_cols,
            key="selected_background_column",
            index=4,
        )

        levensduur_analysis_button = st.form_submit_button(
            "🚀 Start levensduur analyse"
        )

    # Final result triggered by the selection form
    if levensduur_analysis_button:
        # 1. Map dth values based on ranges
        df = st.session_state.df.copy()
        input_df = st.session_state.input_data

        # Initialize dth column with NaN
        df["dth"] = float("nan")

        # Fill dth values based on ranges in input_df
        for _, row in input_df.iterrows():
            mask = (df["c"] >= row["van"]) & (df["c"] <= row["tot"])
            df.loc[mask, "dth"] = row["dth"]

        # Store the updated dataframe in session state for further use
        st.session_state.df_analyzed = df

        st.session_state.levensduur_analysis_ready = True
        st.session_state.final_selected_column = selected_column

        current_year = datetime.now().year
        AHN5 = 2023

        columns_to_drop = [
            "z3_ref",
            "z4_ref",
            "z34_ref",
            "z45_ref",
            "z35_ref",
            "z34_avg",
            "z34_std",
            "z35_avg",
            "z35_std",
            "z45_avg",
            "z45_std",
            "diff_34",
            "diff_45",
            "diff_35",
        ]

        columns_to_drop.remove(selected_column)
        df.drop(columns=columns_to_drop, inplace=True)

        analysis_summary = []

        for levensduur in [5, 10, 15, 20, 25, 30]:
            year_col = f"z_{current_year + levensduur}"
            df[year_col] = (
                df["z5_ref"]
                - ((current_year - AHN5) + levensduur) * df[selected_column]
            )

            # Calculate percentage meeting DTH
            # We only count rows where dth is not NaN
            mask = df["dth"].notna()
            if mask.any():
                voldoet_pct = (
                    df.loc[mask, year_col] >= df.loc[mask, "dth"]
                ).mean() * 100
                analysis_summary.append(
                    {
                        "Levensduur (jaar)": levensduur,
                        "Jaar": current_year + levensduur,
                        "Percentage Voldoet (%)": round(voldoet_pct, 2),
                    }
                )

        st.subheader("📋 Levensduur Analyse Resultaten")
        st.dataframe(df, use_container_width=True)

        if analysis_summary:
            st.divider()
            st.subheader("🏁 Percentage dat voldoet aan DTH")
            st.markdown(
                "Percentage van de dijksecties waar de toekomstige hoogte voldoet aan de opgegeven dijktafelhoogte."
            )
            st.dataframe(pd.DataFrame(analysis_summary), use_container_width=True)

    # 2. Final analysis configuration form (visible once lifecycle analysis is ready)
    if st.session_state.get("levensduur_analysis_ready"):
        st.divider()
        st.info(
            f"Basis succesvol berekend met: **{st.session_state.final_selected_column}**"
        )

        current_year = datetime.now().year
        AHN5 = 2023

        with st.form("ophoging_form", clear_on_submit=False):
            st.subheader("🏗️ Bereken Benodigde Ophoging")
            st.markdown(
                "Selecteer de gewenste levensduur en zettingsfactor voor de definitieve berekening."
            )

            final_levensduur = st.selectbox(
                "Selecteer levensduur (jaar):",
                options=[5, 10, 15, 20, 25, 30],
                index=3,  # Default to 20 years
            )

            zettingsfactor = st.number_input(
                "Zettingsfactor:",
                min_value=1.0,
                max_value=3.0,
                value=1.3,
                step=0.1,
                help="Factor om rekening te houden met extra zetting na ophoging.",
            )

            calculate_ophoging_button = st.form_submit_button(
                "🚀 Bereken benodigde ophoging"
            )

        if calculate_ophoging_button:
            st.session_state.ophoging_ready = True
            st.session_state.final_levensduur_selected = final_levensduur
            st.session_state.final_zettingsfactor = zettingsfactor

        if st.session_state.get("ophoging_ready"):
            ld = st.session_state.final_levensduur_selected
            zf = st.session_state.final_zettingsfactor
            target_year = current_year + ld
            target_col = f"z_{target_year}"

            # Use a copy of the analyzed dataframe
            df_final = st.session_state.df_analyzed.copy()

            # Recalculate or ensure target year column exists
            df_final[target_col] = (
                df_final["z5_ref"]
                - ((current_year - AHN5) + ld)
                * df_final[st.session_state.final_selected_column]
            )

            # Calculate required raising: max(0, DTH - z_future) * factor
            # Initial raw calculation
            df_final["raw_ophoging"] = 0.0
            mask = df_final["dth"].notna()
            df_final.loc[mask, "raw_ophoging"] = (
                (df_final.loc[mask, "dth"] - df_final.loc[mask, target_col])
                .clip(lower=0) * zf
            )
            
            # Apply spatial smoothing (50m bins) and conservative aggregation (max)
            # We use (c // MINIMALE_BREEDTE_OPHOGING) to create 50m buckets
            df_final["bin"] = (df_final["c"] // MINIMALE_BREEDTE_OPHOGING).astype(int)
            df_final["max_ophoging_in_bin"] = df_final.groupby("bin")["raw_ophoging"].transform("max")
            
            # Apply stepping (round up to nearest 0.1m)
            # Using math.ceil approach via numpy: np.ceil(val / step) * step
            import numpy as np
            df_final["benodigde_ophoging"] = (
                np.ceil(df_final["max_ophoging_in_bin"] / STAP_GROOTTE_OPHOGING) * STAP_GROOTTE_OPHOGING
            ).round(2) # round(2) to avoid floating point precision artifacts (0.300000000004)

            # Cleanup temporary columns for cleaner display
            df_final.drop(columns=["raw_ophoging", "bin", "max_ophoging_in_bin"], inplace=True)
            
            st.divider()
            st.success(
                f"Ophoging berekend voor levensduur van **{ld} jaar** ({target_year}) met zettingsfactor **{zf}**."
            )

            st.subheader("🏁 Definitief Resultaat")
            st.dataframe(df_final, use_container_width=True)

            # Display metrics
            raise_mask = df_final["benodigde_ophoging"] > 0
            avg_raising = df_final.loc[raise_mask, "benodigde_ophoging"].mean()
            max_raising = df_final["benodigde_ophoging"].max()
            num_sections = raise_mask.sum()

            m1, m2, m3 = st.columns(3)
            m1.metric(
                "Gemiddelde ophoging (m)",
                f"{avg_raising:.3f}" if not pd.isna(avg_raising) else "0.000",
            )
            m2.metric("Maximale ophoging (m)", f"{max_raising:.3f}")
            m3.metric("Aantal secties met ophoging", f"{num_sections}")

            # 3. Visualization: Height vs Raising chart
            st.divider()
            st.subheader("📈 Visualisatie: Hoogte vs Ophoging")
            
            # Calculate current height (z_nu)
            df_final["z_nu"] = (
                df_final["z5_ref"]
                - ((current_year - AHN5) * df_final[st.session_state.final_selected_column])
            )

            # Create figure with secondary y-axis
            fig = make_subplots(specs=[[{"secondary_y": True}]])

            # Add traces
            fig.add_trace(
                go.Scatter(
                    x=df_final["c"],
                    y=df_final["z_nu"],
                    name="Huidige Hoogte (m)",
                    line=dict(color="#007bff", width=2),
                    hovertemplate="Afstand: %{x}m<br>Huidige Hoogte: %{y:.3f}m"
                ),
                secondary_y=False,
            )

            fig.add_trace(
                go.Scatter(
                    x=df_final["c"],
                    y=df_final[target_col],
                    name=f"Toekomstige Hoogte ({target_year})",
                    line=dict(color="#007bff", width=2, dash='dash'),
                    hovertemplate="Afstand: %{x}m<br>Toekomstige Hoogte: %{y:.3f}m"
                ),
                secondary_y=False,
            )

            fig.add_trace(
                go.Scatter(
                    x=df_final["c"],
                    y=df_final["benodigde_ophoging"],
                    name="Benodigde Ophoging (m)",
                    fill='tozeroy',
                    line=dict(color="#ff4b4b", width=1),
                    hovertemplate="Afstand: %{x}m<br>Ophoging: %{y:.3f}m"
                ),
                secondary_y=True,
            )

            # Add DTH as a reference line if available
            if "dth" in df_final.columns:
                 fig.add_trace(
                    go.Scatter(
                        x=df_final["c"],
                        y=df_final["dth"],
                        name="DTH (Referentie)",
                        line=dict(color="#28a745", width=2, dash='dash'),
                        hovertemplate="Afstand: %{x}m<br>DTH: %{y:.3f}m"
                    ),
                    secondary_y=False,
                )

            # Add figure title and labels
            fig.update_layout(
                title_text=f"Hoogteprofiel en Ophoging (Projectie {target_year})",
                hovermode="x unified",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
            )

            # Set axes titles
            fig.update_xaxes(title_text="Afstand c (m)")
            fig.update_yaxes(title_text="<b>Hoogte</b> (m reference)", secondary_y=False)
            fig.update_yaxes(title_text="<b>Ophoging</b> (m)", secondary_y=True)

            st.plotly_chart(fig, use_container_width=True)
