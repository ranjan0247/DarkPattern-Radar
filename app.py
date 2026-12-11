import streamlit as st
from radar_engine import analyze_checkout

st.set_page_config(page_title="DarkPattern Radar", page_icon="🛡️", layout="wide")
st.title("🛡️ DarkPattern Radar — E-Commerce Checkout Guard")
st.caption("Spot. Compare. Pay Fair. | Introduction to Design Thinking Prototype")

uploaded = st.file_uploader("Upload a checkout page screenshot (PNG / JPG)", type=["png", "jpg", "jpeg"])

if uploaded:
    with st.spinner("Scanning UI for hidden fees & dark patterns..."):
        result = analyze_checkout(uploaded.read(), source_name=uploaded.name)

    col1, col2 = st.columns([1.2, 1])

    with col1:
        st.subheader("Visual Risk Overlay")
        st.image(result["annotated_image"], use_container_width=True)

    with col2:
        st.subheader("Checkout Audit Report")
        pd = result["price_diff"]
        status = result["status"]

        # Show green Great Deal banner whenever final price is below base price
        if pd["is_great_deal"]:
            st.success(
                f"🎉 Great Deal! You are paying ₹{pd['savings']:.2f} ({pd['pct_saved']}%) LESS than the base price!"
            )

        if status == "HIGH RISK":
            st.error(f"🚨 Overall Verdict: {status}")
        elif status == "CAUTION":
            st.warning(f"⚠️ Overall Verdict: {status}")
        else:
            st.success(f"✅ Overall Verdict: {status}")

        m1, m2, m3 = st.columns(3)
        m1.metric("Base / MRP Price", f"₹{pd['base_price']:.2f}" if pd["base_price"] is not None else "Not shown")
        m2.metric("Final Payable", f"₹{pd['final_price']:.2f}" if pd["final_price"] is not None else "Not shown")

        if pd["is_great_deal"]:
            m3.metric("Net Discount Saved", f"-₹{pd['savings']:.2f}", f"-{pd['pct_saved']}% off", delta_color="normal")
        else:
            m3.metric(
                "Extra Amount Paid",
                f"+₹{pd['extra_charge']:.2f}",
                f"+{pd['pct_increase']}%" if pd["base_price"] else "Itemized fees",
                delta_color="inverse",
            )

        if pd["itemized_extras"]:
            st.markdown("### Breakdown of Extra Charges")
            for item in pd["itemized_extras"]:
                st.write(f"- **{item['label']}**: `₹{item['amount']:.2f}`")

        st.markdown("### Flagged Manipulative Patterns")
        if result["findings"]:
            for f in result["findings"]:
                st.write(f"- **{f['category']}**: `{f['matched_text']}`")
        else:
            st.write("No deceptive UI keywords detected.")

        with st.expander("View Raw OCR Extracted Text"):
            st.text(result["raw_text"])