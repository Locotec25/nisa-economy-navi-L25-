import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
from google import genai
from google.genai import types

# ==========================================
# 0. ページ基本設定（スマホ画面最適化）
# ==========================================
st.set_page_config(
    page_title="NISA経済構造ナビ（試作版）",
    page_icon="📘",
    layout="centered",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    .block-container { padding-top: 1.2rem; padding-bottom: 3rem; padding-left: 1rem; padding-right: 1rem; }
    h1 { font-size: 1.45rem !important; }
    h2, h3 { font-size: 1.15rem !important; }
    .stTabs [data-baseweb="tab-list"] { gap: 4px; }
    .stTabs [data-baseweb="tab"] { padding: 8px 10px; font-size: 0.85rem; }
</style>
""", unsafe_allow_html=True)

# SecretsからAPIキーを取得（未設定の場合は画面から入力も可能）
SECRET_API_KEY = st.secrets.get("GEMINI_API_KEY", "")

# ==========================================
# 1. ヘッダー ＆ マスターデータ定義
# ==========================================
st.title("📘 NISA経済構造ナビ")
st.caption("経済ニュースとNISA銘柄（通貨・国・企業・業種）のつながりを学ぶ解説専用ツール")

FUND_MASTER = {
    "オルカン（全世界株式：VT）": {
        "ticker": "VT",
        "currency": "米ドル（約6割）、ユーロ、日本円、英ポンドなど多通貨（為替ヘッジなし）",
        "countries": "米国（約63%）、日本（約5%）、英国、中国、インドなど約50カ国",
        "companies": "Apple, Microsoft, NVIDIA, Amazon, トヨタ自動車, TSMC など約9,000社",
        "sectors": "情報技術、金融、資本財、一般消費財、ヘルスケア"
    },
    "S&P500（米国株式：VOO）": {
        "ticker": "VOO",
        "currency": "米ドル100%（ドル円レートの影響がダイレクトに出る）",
        "countries": "米国100%（構成企業の売上の約4割は海外事業）",
        "companies": "Apple, NVIDIA, Microsoft, Amazon, Alphabet, Meta など約500社",
        "sectors": "情報技術（ハイテク・半導体）、金融、ヘルスケア、通信サービス"
    },
    "TOPIX（日本株式：1306.T）": {
        "ticker": "1306.T",
        "currency": "日本円100%（輸出企業の業績を通じて円安・円高の影響を受ける）",
        "countries": "日本100%",
        "companies": "トヨタ自動車, ソニーG, 三菱UFJ, 日立製作所, キーエンス など約2,000社",
        "sectors": "電気機器、輸送用機器（自動車）、銀行業、情報・通信、卸売業"
    },
    "米国総合債券（AGG）": {
        "ticker": "AGG",
        "currency": "米ドル100%（米金利とドル円レートの両方の影響を受ける）",
        "countries": "米国100%",
        "companies": "米国財務省（米国国債）、政府機関住宅ローン担保証券、高格付け社債",
        "sectors": "国債・政府機関債（約7割）、金融・産業・公益の投資適格社債（約3割）"
    }
}

# 投資助言・推奨表現を防ぐ安全フィルター
def sanitize_ai_text(text: str) -> str:
    ng_words = ["買い推奨", "売り推奨", "投資すべき", "購入すべき", "買い時", "売り時", "おすすめ銘柄"]
    for w in ng_words:
        text = text.replace(w, "（※市場要因の解説）")
    return text + "\n\n---\n*※本解説は経済ニュースと資産構造の一般的な関係性を整理した学習用情報であり、特定の金融商品の売買を勧める意図はありません。*"

# ==========================================
# 2. 設定パネル（銘柄・期間・APIキー）
# ==========================================
with st.expander("⚙️ 対象銘柄・期間・AI設定（タップで開閉）", expanded=False):
    selected_names = st.multiselect(
        "比較・解説するNISA対象クラス",
        list(FUND_MASTER.keys()),
        default=["オルカン（全世界株式：VT）", "S&P500（米国株式：VOO）", "TOPIX（日本株式：1306.T）", "米国総合債券（AGG）"]
    )
    period = st.selectbox("過去データの分析期間", ["1y", "3y", "5y"], index=2)
    input_api_key = st.text_input("Gemini APIキー（Secrets未設定時用）", type="password", value=SECRET_API_KEY)

active_api_key = input_api_key.strip()

if not selected_names:
    st.warning("上の「⚙️ 設定」から1つ以上の銘柄を選択してください。")
    st.stop()

# 市場データの取得（1時間キャッシュ・データ欠損ガード付き）
@st.cache_data(ttl=3600)
def load_market_data(names, p):
    tickers = [FUND_MASTER[n]["ticker"] for n in names] + ["JPY=X"]
    raw = yf.download(tickers, period=p, progress=False)["Close"]
    
    # 1銘柄のみ選択された場合にSeriesになるのを防ぐ
    if isinstance(raw, pd.Series):
        raw = raw.to_frame()
        
    raw = raw.ffill().bfill()
    df = pd.DataFrame(index=raw.index)
    
    for n in names:
        tk = FUND_MASTER[n]["ticker"]
        if tk not in raw.columns or raw[tk].dropna().empty:
            continue
        if not tk.endswith(".T") and "JPY=X" in raw.columns:
            s = (raw[tk] * raw["JPY=X"]).dropna()
        else:
            s = raw[tk].dropna()
            
        if len(s) > 0 and s.iloc[0] != 0:
            df[n] = (s / s.iloc[0]) * 10000
            
    return df.dropna()

df_jpy = load_market_data(selected_names, period)

if df_jpy.empty or len(df_jpy) < 2:
    st.warning("⏳ 市場データ（Yahoo Finance）の取得が一時的に混み合っています。数秒おいてページを再読み込み（リロード）してください。")
    st.stop()

returns = df_jpy.pct_change().dropna()
annual_returns = returns.mean() * 252 * 100
annual_risks = returns.std() * np.sqrt(252) * 100

# ==========================================
# 3. スマホ向け4タブ画面
# ==========================================
tab1, tab2, tab3, tab4 = st.tabs([
    "📰 ニュース解説",
    "📊 過去推移",
    "💰 積立計算",
    "🔍 銘柄の中身"
])

# --- タブ1：経済ニュースと構造解説 ---
with tab1:
    st.subheader("最新経済ニュースと銘柄への影響経路")
    
    @st.cache_data(ttl=1800)
    def fetch_news():
        rss_url = "https://google.com"
        feed = feedparser.parse(rss_url)
        return [{"title": e.title, "link": e.link} for e in feed.entries[:5]]
        
    def generate_explanation(api_key: str, headlines_text: str, details_text: str):
        client = genai.Client(api_key=api_key)
        sys_prompt = (
            "あなたは金融経済の解説講師です。ニュースと銘柄の構成要素（通貨・国・企業・業種）を結びつけ、"
            "なぜ価格に影響し得るのかを教育目的で中立的に解説してください。"
            "「買い」「売り」「おすすめ」「投資すべき」などの投資助言・推奨表現は厳禁です。"
        )
        usr_prompt = (
            f"【対象銘柄と構成】\n{details_text}\n\n"
            f"【最新ニュース】\n{headlines_text}\n\n"
            "重要なニュースを2つ選び、スマホで読みやすいよう以下の形式で簡潔に解説してください。\n"
            "#### ニュース要約\n"
            "- **関連しやすい銘柄**：\n"
            "- **通貨・為替の視点**：\n"
            "- **国・地域の視点**：\n"
            "- **業種・企業の視点**："
        )
        last_error = ""
        # 最新の安定モデルを順番に試す
        for m_name in ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-flash-latest"]:
            try:
                res = client.models.generate_content(
                    model=m_name,
                    contents=usr_prompt,
                    config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0.3)
                )
                return res.text
            except Exception as e:
                last_error = str(e)
                continue
        raise RuntimeError(f"詳細エラー: {last_error}")

    if not active_api_key:
        st.info("画面上部の「⚙️ 設定」に **Gemini APIキー** を入力すると、AIによるニュース解説が動きます。")
    else:
        if st.button("🤖 ニュースの影響をAIで構造解説する", type="primary", use_container_width=True):
            with st.spinner("通貨・国・企業・業種の観点から解説を作成中..."):
                try:
                    headlines_str = "\n".join([f"・{n['title']}" for n in news_list])
                    details_str = "\n".join([
                        f"■{n}: 通貨({FUND_MASTER[n]['currency']}) / 国({FUND_MASTER[n]['countries']}) / 企業({FUND_MASTER[n]['companies']}) / 業種({FUND_MASTER[n]['sectors']})"
                        for n in selected_names
                    ])
                    raw_text = generate_explanation(active_api_key, headlines_str, details_str)
                    with st.container(border=True):
                        st.markdown(sanitize_ai_text(raw_text))
                except Exception as e:
                    st.error(f"AI解説の生成中にエラーが発生しました: {e}")

    news_list = fetch_news()

    with st.container(border=True):
        st.markdown("**📌 最新の経済ヘッドライン**")
        for item in news_list:
            st.markdown(f"・[{item['title']}]({item['link']})")

    @st.cache_data(ttl=3600, show_spinner="通貨・国・企業・業種の観点から解説を作成中...")
    def generate_explanation(api_key: str, headlines_text: str, details_text: str):
        client = genai.Client(api_key=api_key)
        sys_prompt = (
            "あなたは金融経済の解説講師です。ニュースと銘柄の構成要素（通貨・国・企業・業種）を結びつけ、"
            "なぜ価格に影響し得るのかを教育目的で中立的に解説してください。"
            "「買い」「売り」「おすすめ」「投資すべき」などの投資助言・推奨表現は厳禁です。"
        )
        usr_prompt = (
            f"【対象銘柄と構成】\n{details_text}\n\n"
            f"【最新ニュース】\n{headlines_text}\n\n"
            "重要なニュースを2つ選び、スマホで読みやすいよう以下の形式で簡潔に解説してください。\n"
            "#### ニュース要約\n"
            "- **関連しやすい銘柄**：\n"
            "- **通貨・為替の視点**：\n"
            "- **国・地域の視点**：\n"
            "- **業種・企業の視点**："
        )
        for m_name in ["gemini-2.5-flash", "gemini-2.0-flash"]:
            try:
                res = client.models.generate_content(
                    model=m_name,
                    contents=usr_prompt,
                    config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0.3)
                )
                return res.text
            except Exception:
                continue
        raise RuntimeError("AI応答を取得できませんでした。")

    if not active_api_key:
        st.info("画面上部の「⚙️ 設定」に **Gemini APIキー** を入力すると、AIによるニュース解説が動きます。")
    else:
       if st.button("🤖 ニュースの影響をAIで構造解説する", type="primary"):
            try:
                headlines_str = "\n".join([f"・{n['title']}" for n in news_list])
                details_str = "\n".join([
                    f"■{n}: 通貨({FUND_MASTER[n]['currency']}) / 国({FUND_MASTER[n]['countries']}) / 企業({FUND_MASTER[n]['companies']}) / 業種({FUND_MASTER[n]['sectors']})"
                    for n in selected_names
                ])
                raw_text = generate_explanation(active_api_key, headlines_str, details_str)
                with st.container(border=True):
                    st.markdown(sanitize_ai_text(raw_text))
            except Exception as e:
                st.error(f"AI解説の生成中にエラーが発生しました: {e}")

# --- タブ2：過去パフォーマンス比較 ---
with tab2:
    st.subheader("円建て換算の過去推移（開始=1万円）")
    st.line_chart(df_jpy, height=280)
    
    st.markdown("**年率リターンと価格変動幅（リスク）**")
    summary = pd.DataFrame({
        "年率リターン": annual_returns.map(lambda x: f"{x:+.1f}%"),
        "変動幅(リスク)": annual_risks.map(lambda x: f"{x:.1f}%"),
        "効率性": ((returns.mean() * 252) / (returns.std() * np.sqrt(252))).map(lambda x: f"{x:.2f}")
    })
    st.dataframe(summary, width="stretch")


# --- タブ3：リスク考慮型 3シナリオ積立計算 ---
with tab3:
    st.subheader("リスク考慮型 積立シミュレーション")
    with st.container(border=True):
        sim_fund = st.selectbox("参考にする銘柄", selected_names)
        p_rate = float(annual_returns[sim_fund])
        p_risk = float(annual_risks[sim_fund])
        
        use_past = st.checkbox(f"実績値を使用（年率 {p_rate:.1f}% / 変動幅 {p_risk:.1f}%）", value=True)
        if use_past:
            rate = max(-5.0, min(15.0, p_rate))
            risk = p_risk
        else:
            rate = st.slider("想定年率リターン（%）", 0.0, 12.0, 5.0, 0.5)
            risk = st.slider("想定変動幅・リスク（%）", 1.0, 30.0, 15.0, 1.0)

        col_s1, col_s2 = st.columns(2)
        with col_s1:
            monthly_amount = st.number_input("毎月積立（万円）", min_value=1, max_value=30, value=5)
        with col_s2:
            years = st.number_input("積立期間（年）", min_value=5, max_value=35, value=20)

    np.random.seed(42)
    n_sim, months, dt = 1000, years * 12, 1 / 12
    z = np.random.normal(0, 1, size=(n_sim, months))
    m_ret = np.exp(((rate / 100) - 0.5 * (risk / 100)**2) * dt + (risk / 100) * np.sqrt(dt) * z)

    paths = np.zeros((n_sim, months))
    prin_path = np.zeros(months)
    cur_p = 0.0
    for m in range(months):
        add = monthly_amount if cur_p + monthly_amount <= 1800 else max(0.0, 1800.0 - cur_p)
        cur_p += add
        prin_path[m] = cur_p
        paths[:, m] = ((paths[:, m - 1] if m > 0 else np.zeros(n_sim)) + add) * m_ret[:, m]

    y_idx = [y * 12 - 1 for y in range(1, years + 1)]
    y_assets = paths[:, y_idx]
    opt = np.percentile(y_assets, 90, axis=0)
    std = np.percentile(y_assets, 50, axis=0)
    pes = np.percentile(y_assets, 10, axis=0)
    prins = prin_path[y_idx]

    r1c1, r1c2 = st.columns(2)
    r1c1.metric("投資元本累計", f"{prins[-1]:,.0f} 万円")
    r1c2.metric("標準（中央値）", f"{std[-1]:,.0f} 万円", f"{std[-1]-prins[-1]:+,.0f}万円")

    r2c1, r2c2 = st.columns(2)
    r2c1.metric("楽観（上位10%）", f"{opt[-1]:,.0f} 万円")
    r2c2.metric("悲観（下位10%）", f"{pes[-1]:,.0f} 万円")

    chart_df = pd.DataFrame({
        "楽観(上位10%)": np.round(opt, 0),
        "標準(中央値)": np.round(std, 0),
        "悲観(下位10%)": np.round(pes, 0),
        "投資元本": np.round(prins, 0)
    }, index=[f"{y}年" for y in range(1, years + 1)])
    st.line_chart(chart_df, height=260)

# --- タブ4：銘柄の中身（通貨・国・企業・業種） ---
with tab4:
    st.subheader("銘柄の構成要素（通貨・国・企業・業種）")
    for name in selected_names:
        info = FUND_MASTER[name]
        with st.container(border=True):
            st.markdown(f"**📘 {name}**")
            st.markdown(f"- **通貨**：{info['currency']}")
            st.markdown(f"- **対象国**：{info['countries']}")
            st.markdown(f"- **代表企業**：{info['companies']}")
            st.markdown(f"- **主要業種**：{info['sectors']}")

st.divider()
st.caption("【免責事項】本アプリは金融・経済の仕組みを学ぶための解説・シミュレーションツールであり、特定の金融商品の売買・投資助言を行うものではありません。最終的な判断はご自身の責任で行ってください。")

