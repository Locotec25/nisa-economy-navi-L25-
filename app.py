import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
import requests
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types

# ==========================================
# 0. ページ基本設定（スマホ最適化）
# ==========================================
st.set_page_config(
    page_title="NISA経済構造ナビ",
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

JST = timezone(timedelta(hours=9))

# ==========================================
# 1. Secrets読み込み
# ==========================================
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
ADMIN_ID = str(st.secrets.get("ADMIN_GITHUB_ID", "")).strip().lower()
ADMIN_EMAIL = str(st.secrets.get("ADMIN_EMAIL", "")).strip().lower()
EMERGENCY_PASS = str(st.secrets.get("EMERGENCY_ADMIN_PASS", ""))
ALLOWED_IDS = [str(x).strip().lower() for x in st.secrets.get("ALLOWED_GITHUB_IDS", [])]

# GitHub OAuth設定（[auth]と[auth.github]から読み込み）
auth_cfg = st.secrets.get("auth", {})
gh_cfg = auth_cfg.get("github", {})
CLIENT_ID = gh_cfg.get("client_id", "")
CLIENT_SECRET = gh_cfg.get("client_secret", "")
REDIRECT_URI = auth_cfg.get("redirect_uri", "")

@st.cache_resource
def get_system_state():
    return {"logs": [], "maintenance": False}

sys_state = get_system_state()

def record_log(user_id: str, name: str, action: str):
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")
    sys_state["logs"].append({"日時(JST)": now_str, "GitHub_ID": user_id, "表示名": name, "操作": action})

if "gh_user" not in st.session_state:
    st.session_state.gh_user = None

# ==========================================
# 2. GitHub OAuth コールバック処理（認証後の戻り受け取り）
# ==========================================
if "code" in st.query_params and st.session_state.gh_user is None:
    code = st.query_params["code"]
    try:
        # 1. 認可コードをアクセストークンに交換
        token_res = requests.post(
            "https://github.com",
            headers={"Accept": "application/json"},
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
            timeout=10
        ).json()

        access_token = token_res.get("access_token")
        if access_token:
            # 2. トークンを使ってGitHubユーザー情報を取得
            user_res = requests.get(
                "https://github.com",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10
            ).json()

            st.session_state.gh_user = {
                "id": str(user_res.get("login", "")).strip().lower(),
                "email": str(user_res.get("email") or "").strip().lower(),
                "name": user_res.get("name") or user_res.get("login") or "GitHubユーザー"
            }
            st.query_params.clear()
            st.rerun()
        else:
            st.error(f"GitHub認証トークンの取得に失敗しました: {token_res.get('error_description', '')}")
            st.query_params.clear()
    except Exception as e:
        st.error(f"GitHub通信エラー: {e}")
        st.query_params.clear()

# ==========================================
# 3. 未ログイン時：GitHubログイン画面 ＋ 緊急パスコード
# ==========================================
if st.session_state.gh_user is None:
    st.title("🔐 NISA経済構造ナビ ログイン")
    st.caption("経済ニュースとNISA銘柄（通貨・国・企業・業種）のつながりを学ぶ解説専用ツール")
    
    with st.container(border=True):
        st.write("ご利用にはGitHubアカウントでのログインが必要です。")
        if CLIENT_ID and REDIRECT_URI:
            auth_url = f"https://github.com{CLIENT_ID}&redirect_uri={REDIRECT_URI}&scope=read:user%20user:email"
            st.link_button("🐙 GitHubでログインする", auth_url, type="primary", use_container_width=True)
        else:
            st.warning("Secrets の client_id または redirect_uri が未設定です。")

    with st.expander("🛠️ 作成者用：緊急ログイン（GitHub認証トラブル時）"):
        em_input = st.text_input("緊急パスコード", type="password")
        if st.button("管理者として緊急ログイン"):
            if EMERGENCY_PASS and em_input == EMERGENCY_PASS:
                st.session_state.gh_user = {
                    "id": ADMIN_ID or "admin_emergency",
                    "email": ADMIN_EMAIL,
                    "name": "作成者（緊急モード）"
                }
                record_log(ADMIN_ID or "emergency_admin", "作成者(緊急)", "緊急パスコードログイン")
                st.rerun()
            else:
                st.error("パスコードが一致しません。")
    st.stop()

# ==========================================
# 4. ログイン後の権限判定 ＆ ヘッダー
# ==========================================
current_id = st.session_state.gh_user["id"]
current_email = st.session_state.gh_user["email"]
display_name = st.session_state.gh_user["name"]

is_admin = (
    (ADMIN_ID != "" and current_id == ADMIN_ID) or
    (ADMIN_EMAIL != "" and current_email == ADMIN_EMAIL) or
    (display_name == "作成者（緊急モード）")
)

if not is_admin:
    if ALLOWED_IDS and (current_id not in ALLOWED_IDS):
        st.error("⛔ このGitHubアカウントには利用権限がありません。")
        st.info(f"認識されたあなたのGitHub ID: `{current_id}`\n\n管理者にこのIDを伝えて許可リストへ追加してもらってください。")
        if st.button("ログアウトして別アカウントで入り直す"):
            st.session_state.gh_user = None
            st.rerun()
        st.stop()

if "login_logged" not in st.session_state:
    record_log(current_id, display_name, "ログイン成功")
    st.session_state.login_logged = True

col_h1, col_h2 = st.columns([3, 1])
with col_h1:
    role_badge = "👑 作成者（管理者）" if is_admin else "👤 認証ユーザー"
    st.caption(f"{role_badge}：**{display_name}** (`{current_id}`)")
with col_h2:
    if st.button("ログアウト", use_container_width=True):
        record_log(current_id, display_name, "ログアウト")
        st.session_state.gh_user = None
        st.session_state.pop("login_logged", None)
        st.rerun()

if is_admin:
    with st.expander("🛠️ 【作成者専用】アクセス解析・メンテナンス管理", expanded=False):
        st.success(f"作成者として認証中（認識ID: `{current_id}`）")
        maint = st.toggle("AIニュース解説を一時停止（メンテナンス表示にする）", value=sys_state["maintenance"])
        if maint != sys_state["maintenance"]:
            sys_state["maintenance"] = maint
            record_log(current_id, display_name, f"メンテナンスモード変更: {maint}")
            st.rerun()

        st.markdown("**📊 アクセス解析ログ**")
        if sys_state["logs"]:
            df_logs = pd.DataFrame(sys_state["logs"])
            c1, c2 = st.columns(2)
            c1.metric("総アクション数", f"{len(df_logs)} 回")
            c2.metric("アクティブ人数", f"{df_logs['GitHub_ID'].nunique()} 名")
            st.dataframe(df_logs.iloc[::-1], use_container_width=True, hide_index=True)
            csv_bytes = df_logs.to_csv(index=False).encode("utf-8-sig")
            st.download_button("📥 ログをCSVでダウンロード", csv_bytes, "nisa_navi_logs.csv", "text/csv")
        else:
            st.info("まだログはありません。")

if is_admin:
    with st.expander("🛠️ 【作成者専用】アクセス解析・メンテナンス管理", expanded=False):
        st.success(f"作成者として認証中（認識ID: `{current_id}` / メール: `{current_email}`）")
        
        # メンテナンスモード切替スイッチ
        maint = st.toggle("AIニュース解説を一時停止（メンテナンス表示にする）", value=sys_state["maintenance"])
        if maint != sys_state["maintenance"]:
            sys_state["maintenance"] = maint
            record_log(current_id, display_name, f"メンテナンスモード変更: {maint}")
            st.rerun()

        st.markdown("**📊 アクセス解析ログ**")
        if sys_state["logs"]:
            df_logs = pd.DataFrame(sys_state["logs"])
            c1, c2 = st.columns(2)
            c1.metric("総アクション数", f"{len(df_logs)} 回")
            c2.metric("アクティブ人数", f"{df_logs['GitHub_ID'].nunique()} 名")
            st.dataframe(df_logs.iloc[::-1], use_container_width=True, hide_index=True)
            
            csv_bytes = df_logs.to_csv(index=False).encode("utf-8-sig")
            st.download_button("📥 ログをCSVでダウンロード", csv_bytes, "nisa_navi_logs.csv", "text/csv")
        else:
            st.info("まだログはありません。")

# ==========================================
# 4. メインアプリ：NISA経済構造ナビ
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

# 非推奨・投資助言防止の自動フィルター
def sanitize_ai_text(text: str) -> str:
    ng_words = ["買い推奨", "売り推奨", "投資すべき", "購入すべき", "買い時", "売り時", "おすすめ銘柄"]
    for w in ng_words:
        text = text.replace(w, "（※市場要因の解説）")
    return text + "\n\n---\n*※本解説は経済ニュースと資産構造の一般的な関係性を整理した学習用情報であり、特定の金融商品の売買を勧める意図はありません。*"

# 設定パネル
with st.expander("⚙️ 対象銘柄・分析期間の設定（タップで開閉）", expanded=False):
    selected_names = st.multiselect(
        "比較・解説するNISA対象クラス",
        list(FUND_MASTER.keys()),
        default=["オルカン（全世界株式：VT）", "S&P500（米国株式：VOO）", "TOPIX（日本株式：1306.T）", "米国総合債券（AGG）"]
    )
    period = st.selectbox("過去データの分析期間", ["1y", "3y", "5y"], index=2)

if not selected_names:
    st.warning("上の「⚙️ 設定」から1つ以上の銘柄を選択してください。")
    st.stop()

@st.cache_data(ttl=3600)
def load_market_data(names, p):
    tickers = [FUND_MASTER[n]["ticker"] for n in names] + ["JPY=X"]
    raw = yf.download(tickers, period=p)["Close"].ffill().dropna()
    df = pd.DataFrame(index=raw.index)
    for n in names:
        tk = FUND_MASTER[n]["ticker"]
        s = raw[tk] * raw["JPY=X"] if not tk.endswith(".T") else raw[tk]
        df[n] = (s / s.iloc[0]) * 10000
    return df

df_jpy = load_market_data(selected_names, period)
returns = df_jpy.pct_change().dropna()
annual_returns = returns.mean() * 252 * 100
annual_risks = returns.std() * np.sqrt(252) * 100

# 4タブ構成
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

    news_list = fetch_news()

    with st.container(border=True):
        st.markdown("**📌 最新の経済ヘッドライン**")
        for item in news_list:
            st.markdown(f"・[{item['title']}]({item['link']})")

    # 1時間キャッシュ付きAI解説関数（API節約・連打対策）
    @st.cache_data(ttl=3600, show_spinner="通貨・国・企業・業種の観点から解説を作成中...")
    def generate_cached_explanation(headlines_text: str, details_text: str):
        client = genai.Client(api_key=GEMINI_API_KEY)
        sys_prompt = """
        あなたは金融経済の解説講師です。ニュースと銘柄の構成要素（通貨・国・企業・業種）を結びつけ、
        なぜ価格に影響し得るのかを教育目的で中立的に解説してください。
        「買い」「売り」「おすすめ」「投資すべき」などの投資助言・推奨表現は厳禁です。
        """
        usr_prompt = f"""
        【対象銘柄と構成】\n{details_text}\n\n【最新ニュース】\n{headlines_text}\n
        重要なニュースを2つ選び、スマホで読みやすいよう以下の形式で簡潔に解説してください。
        #### ニュース要約
        - **関連しやすい銘柄**：
        - **通貨・為替の視点**：
        - **国・地域の視点**：
        - **業種・企業の視点**：
        """
                    # 1時間キャッシュ付きAI解説関数（API節約・連打対策）
    @st.cache_data(ttl=3600, show_spinner="通貨・国・企業・業種の観点から解説を作成中...")
    def generate_cached_explanation(headlines_text: str, details_text: str):
        client = genai.Client(api_key=GEMINI_API_KEY)
        sys_prompt = """
        あなたは金融経済の解説講師です。ニュースと銘柄の構成要素（通貨・国・企業・業種）を結びつけ、
        なぜ価格に影響し得るのかを教育目的で中立的に解説してください。
        「買い」「売り」「おすすめ」「投資すべき」などの投資助言・推奨表現は厳禁です。
        """
        usr_prompt = f"""
        【対象銘柄と構成】\n{details_text}\n\n【最新ニュース】\n{headlines_text}\n
        重要なニュースを2つ選び、スマホで読みやすいよう以下の形式で簡潔に解説してください。
        #### ニュース要約
        - **関連しやすい銘柄**：
        - **通貨・為替の視点**：
        - **国・地域の視点**：
        - **業種・企業の視点**：
        """
        models_to_try = ["gemini-2.5-flash", "gemini-2.0-flash"]
        for m_name in models_to_try:
            try:
                res = client.models.generate_content(model=m_name, contents=usr_prompt, config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0.3))
                return res.text
            except Exception:
                continue
        raise RuntimeError("AIモデルの応答を取得できませんでした。")
