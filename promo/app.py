import streamlit as st

st.set_page_config(
    page_title="Deal Bot - Steam & Epic price alerts",
    page_icon="🕹️",
    layout="centered",
)

st.markdown(
    """
    <style>
        .block-container { padding-top: 3rem; }
        .hero { text-align: center; padding: 2rem 0 0.5rem; }
        .hero h1 { font-size: 2.6rem; margin-bottom: 0.25rem; }
        .badge { font-size: 0.95rem; color: #58a6ff; }
        .cmd {
            background: #161b22; border: 1px solid #30363d; border-radius: 8px;
            padding: 0.35rem 0.7rem; margin: 0.2rem 0;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        }
        .cmd code { color: #7ee787; }
        .muted { color: #8b949e; }
        .footer { text-align: center; color: #8b949e; margin-top: 3rem; font-size: 0.85rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
        <h1>🕹️ Deal Bot</h1>
        <div class="badge">Your personal Steam &amp; Epic price watchdog on Telegram</div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.link_button(
    "Open in Telegram →",
    "https://t.me/elharakimm_bot",
    type="primary",
    use_container_width=True,
)

st.markdown("")

col1, col2, col3 = st.columns(3)
col1.metric("Games", "Wishlist", "track any title")
col2.metric("Alerts", "24/7", "lowest price ever")
col3.metric("Stores", "2", "Steam + Epic")

st.divider()

st.subheader("What it does")
st.markdown(
    """
- **All-time low alerts** – pings you the moment a wishlisted game hits its cheapest price ever.
- **Price drop alerts** – you set the discount threshold (`/min_discount`), the bot notifies you when it's crossed.
- **Free game alerts** – flags Epic freebies that match your wishlist.
- **Daily checks at 09:00 & 18:00** – plus instant checks any time with `/check`.
    """,
)

st.subheader("Commands")
for cmd, desc in [
    ("/add <game>", "add a game to your wishlist"),
    ("/list", "show your wishlist with current prices"),
    ("/remove <game>", "remove a game"),
    ("/check", "force a price check right now"),
    ("/min_discount <0-95>", "set the minimum discount % for alerts"),
    ("/help", "list all commands"),
]:
    st.markdown(f'<div class="cmd"><code>{cmd}</code> &nbsp;—&nbsp; <span class="muted">{desc}</span></div>', unsafe_allow_html=True)

st.divider()

st.markdown(
    '<div class="footer">Free · no ads · open source — '
    '<a href="https://github.com/elharakimm/deal-bot">github.com/elharakimm/deal-bot</a><br>'
    "Part of <a href='https://pythongreatagain.com'>Make Python Great Again</a></div>",
    unsafe_allow_html=True,
)
