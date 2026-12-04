import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import feedparser
from google import genai
from google.genai import types

st.set_page_config(
    page_title="NISA経済構造ナビ",
    page_icon="📘",
    layout="centered",
    initial_sidebar_state="collapsed"
)

import streamlit as st
import pandas as pd
from datetime import datetime, timezone, timedelta

# 日本時間（JST）の定義
JST = timezone(timedelta(hours=9))

# ==========================================
# 1. ユーザー・パスワード設定（本番は st.secrets から読み込み）
# ==========================================
# Streamlit Cloud の Secrets に以下のように設定しておくと安全です：
# [users]
# admin = "admin_pass_999"
# tanaka = "vietnam2026"
# site_a = "genba1234"
USERS = st.secrets.get("users", {
    "admin": "admin1234",      # 管理者アカウント（アクセス解析が見られる）
    "staff": "genba2026"       # 一般利用者アカウント（共有用パスワード）
})

# ==========================================
# 2. アクセスログ保持用（サーバー稼働中の簡易メモリ保存）
# ==========================================
@st.cache_resource
def get_access_logs():
    return []  # サーバー再起動まで全ユーザーのアクセス履歴を保持

access_logs = get_access_logs()

def record_log(username: str, action: str):
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")
    access_logs.append({"日時(日本時間)": now_str, "ユーザーID": username, "操作内容": action})

# ==========================================
# 3. 簡易ログイン画面の制御
# ==========================================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = ""

if not st.session_state.logged_in:
    st.title("🔒 関係者専用ログイン")
    st.caption("このアプリは許可されたメンバーのみ利用できます。IDとパスワードを入力してください。")
    
    with st.container(border=True):
        input_id = st.text_input("ユーザーID")
        input_pw = st.text_input("パスワード", type="password")
        
        if st.button("ログインする", type="primary", use_container_width=True):
            if input_id in USERS and USERS[input_id] == input_pw:
                st.session_state.logged_in = True
                st.session_state.username = input_id
                record_log(input_id, "ログイン成功")
                st.rerun()  # 画面を再読み込みしてメインアプリを表示
            else:
                record_log(input_id or "未入力", "ログイン失敗")
                st.error("ユーザーIDまたはパスワードが正しくありません。")
    
    # ログインしていない場合はここで処理を完全に停止（メイン画面を隠す）
    st.stop()

import streamlit as st
import pandas as pd

# ==========================================
# 作成者専用：GitHubアカウント認証＆管理者パネル
# ==========================================
ADMIN_EMAIL = st.secrets.get("ADMIN_GITHUB_EMAIL", "")

# 画面の一番下（フッター）などに目立たないように管理者ログイン導線を配置
with st.expander("🛠️ 作成者（管理者）メニュー"):
    # 未ログインの場合
    if not st.user.is_logged_in:
        st.caption("アプリの作成者・管理者はこちらからGitHubアカウントで認証できます。")
        if st.button("🐙 GitHubアカウントで作成者ログイン", use_container_width=True):
            st.login("github")
    
    # GitHubでログイン済みの場合
    else:
        user_email = st.user.get("email", "")
        user_name = st.user.get("name", "GitHubユーザー")
        
        # 本人確認（Secretsに登録した作成者のメールアドレスと一致するかチェック）
        if user_email == ADMIN_EMAIL and ADMIN_EMAIL != "":
            st.success(f"✅ 作成者認証済み：{user_name} ({user_email})")
            
            # --- ここから下に作成者だけが使える機能を配置 ---
            st.subheader("📊 管理者専用：アクセス解析・メンテナンス")
            
            # 1. メンテナンスモード切替（セッション中やDB連携で制御）
            maint_mode = st.toggle("AI解説機能を一時停止（メンテナンス表示にする）", value=False)
            if maint_mode:
                st.warning("現在、一般ユーザーにはメンテナンス中と表示されます。")
            
            # 2. アクセスログの表示（先ほどの access_logs を表示）
            if "access_logs" in globals() and access_logs:
                log_df = pd.DataFrame(access_logs)
                st.dataframe(log_df.iloc[::-1], use_container_width=True, hide_index=True)
            else:
                st.info("現在のセッションに記録されたアクセスログはありません。")
                
        else:
            # 作成者以外の他人がGitHubログインした場合のブロック処理
            st.error("⛔ このGitHubアカウントには管理者権限がありません。")
        
        if st.button("ログアウト（GitHub認証解除）"):
            st.logout()

# ==========================================
# 4. ログイン後のヘッダー（ログアウト＆管理者用アクセス解析）
# ==========================================
col_user, col_logout = st.columns([3, 1])
with col_user:
    st.caption(f"👤 ログイン中: **{st.session_state.username}**")
with col_logout:
    if st.button("ログアウト", use_container_width=True):
        record_log(st.session_state.username, "ログアウト")
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.rerun()

# 管理者（admin）でログインした時だけ表示されるアクセス解析パネル
if st.session_state.username == "admin":
    with st.expander("📊 【管理者専用】アクセス解析・利用履歴を見る", expanded=False):
        if access_logs:
            log_df = pd.DataFrame(access_logs)
            
            # 集計サマリー
            c1, c2 = st.columns(2)
            c1.metric("総アクション数", f"{len(log_df)} 回")
            c2.metric("アクティブユーザー数", f"{log_df['ユーザーID'].nunique()} 人")
            
            st.dataframe(log_df.iloc[::-1], use_container_width=True, hide_index=True)
            
            # CSVダウンロードボタン
            csv_data = log_df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="📥 アクセスログをCSVでダウンロード",
                data=csv_data,
                file_name="access_logs.csv",
                mime="text/csv"
            )
        else:
            st.info("まだアクセス履歴はありません。")

# ------------------------------------------
# ここから下に、これまでのメインアプリ（音声AIやNISA分析）のコードを配置します
# ------------------------------------------
# 解析ボタンが押された処理の中に1行追加するだけ
record_log(st.session_state.username, f"音声解析実行（業種: {selected_domain}）")

st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; padding-bottom: 3rem; padding-left: 1rem; padding-right: 1rem; }
    h1 { font-size: 1.5rem !important; }
    h2, h3 { font-size: 1.2rem !important; }
    .stTabs [data-baseweb="tab-list"] { gap: 4px; }
    .stTabs [data-baseweb="tab"] { padding: 8px 10px; font-size: 0.85rem; }
</style>
""", unsafe_allow_html=True)

st.title("📘 NISA経済構造ナビ")
st.caption("経済ニュースとNISA銘柄（通貨・国・企業・業種）のつながりを学ぶ解説ツール")

# 【本番用】Streamlit CloudのSecretsからAPIキーを安全に取得
gemini_api_key = st.secrets.get("GEMINI_API_KEY", "")

FUND_MASTER = {
    "オルカン（全世界株式：VT）": {
        "ticker": "VT",
        "currency": "米ドル（約6割）、ユーロ、日本円、英ポンドなど多通貨",
        "countries": "米国（約63%）、日本（約5%）、英国、中国、インドなど約50カ国",
        "companies": "Apple, Microsoft, NVIDIA, Amazon, トヨタ自動車, TSMC など",
        "sectors": "情報技術、金融、資本財、一般消費財、ヘルスケア"
    },
    "S&P500（米国株式：VOO）": {
        "ticker": "VOO",
        "currency": "米ドル100%（ドル円レートの影響がダイレクトに出る）",
        "countries": "米国100%（構成企業の売上の約4割は海外事業）",
        "companies": "Apple, NVIDIA, Microsoft, Amazon, Alphabet, Meta など",
        "sectors": "情報技術（ハイテク・半導体）、金融、ヘルスケア、通信サービス"
    },
    "TOPIX（日本株式：1306.T）": {
        "ticker": "1306.T",
        "currency": "日本円100%（輸出企業の業績を通じて為替の影響を受ける）",
        "countries": "日本100%",
        "companies": "トヨタ自動車, ソニーG, 三菱UFJ, 日立製作所, キーエンス など",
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

def sanitize_ai_text(text: str) -> str:
    ng_words = ["買い推奨", "売り推奨", "投資すべき", "購入すべき", "買い時", "売り時", "おすすめ銘柄"]
    for w in ng_words:
        text = text.replace(w, "（※市場要因の解説）")
    return text + "\n\n---\n*※本解説は経済ニュースと資産構造の一般的な関係性を整理した学習用情報であり、特定の取引を勧める意図はありません。*"

# 設定パネル（APIキー欄を削除し、銘柄と期間のみにスッキリ化）
with st.expander("⚙️ 対象銘柄・期間の設定（タップで開閉）", expanded=False):
    selected_names = st.multiselect(
        "比較・解説する銘柄を選択",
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

tab1, tab2, tab3, tab4 = st.tabs([
    "📰 ニュース解説",
    "📊 過去推移",
    "💰 積立計算",
    "🔍 銘柄の中身"
])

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

    if not gemini_api_key:
        st.warning("現在AI解説機能はメンテナンス中です（管理者設定が必要です）。")
    else:
        if st.button("🤖 ニュースの影響をAIで構造解説する", use_container_width=True):
            with st.spinner("通貨・国・企業・業種の観点から解説を作成中..."):
                try:
                    client = genai.Client(api_key=gemini_api_key)
                    headlines = "\n".join([f"・{n['title']}" for n in news_list])
                    details = "\n".join([
                        f"■{n}: 通貨({FUND_MASTER[n]['currency']}) / 国({FUND_MASTER[n]['countries']}) / 企業({FUND_MASTER[n]['companies']}) / 業種({FUND_MASTER[n]['sectors']})"
                        for n in selected_names
                    ])
                    sys_prompt = """
                    あなたは金融経済の解説講師です。ニュースと銘柄の構成要素（通貨・国・企業・業種）を結びつけ、
                    なぜ価格に影響し得るのかを教育目的で中立的に解説してください。
                    「買い」「売り」「おすすめ」などの投資助言・推奨表現は厳禁です。
                    """
                    usr_prompt = f"""
                    【対象銘柄と構成】\n{details}\n\n【最新ニュース】\n{headlines}\n
                    重要なニュースを2つ選び、スマホで読みやすいよう以下の形式で簡潔に解説してください。
                    #### ニュース要約
                    - **関連しやすい銘柄**：
                    - **通貨・為替の視点**：
                    - **国・地域の視点**：
                    - **業種・企業の視点**：
                    """
                    res = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=usr_prompt,
                        config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0.3)
                    )
                    with st.container(border=True):
                        st.markdown(sanitize_ai_text(res.text))
                except Exception as e:
                    st.error(f"現在AI分析が混み合っています。しばらくしてからお試しください。")

with tab2:
    st.subheader("円建て換算の過去推移（開始=1万円）")
    st.line_chart(df_jpy, height=280)
    summary = pd.DataFrame({
        "年率リターン": annual_returns.map(lambda x: f"{x:+.1f}%"),
        "変動幅(リスク)": annual_risks.map(lambda x: f"{x:.1f}%"),
        "効率性": ((returns.mean() * 252) / (returns.std() * np.sqrt(252))).map(lambda x: f"{x:.2f}")
    })
    st.dataframe(summary, use_container_width=True)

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

# Secrets に MAINTENANCE_MODE = "true" と書くだけで即座にメンテナンス表示に切り替わる
is_maintenance = st.secrets.get("MAINTENANCE_MODE", "false").lower() == "true"

if is_maintenance:
    st.warning("🛠️ 現在、AI解説機能のシステムメンテナンスを実施しております。完了までしばらくお待ちください。")
    st.stop()

@st.cache_data(ttl=3600, show_spinner="最新ニュースの解説を生成中...")
def get_cached_news_explanation(headlines_str: str, selected_funds_str: str):
    # ここに Gemini API を呼び出す処理を書く
    # 同じニュース・同じ銘柄の組み合わせなら、1時間はAPIを消費せず即座に結果を返す
    ...

models_to_try = ["gemini-2.5-flash", "gemini-2.0-flash"]  # 優先順に並べる

for model_name in models_to_try:
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=user_prompt,
            config=config
        )
        break  # 成功したらループを抜ける
    except Exception:
        continue  # 失敗したら次の予備モデルで自動再試行

import streamlit as st
import pandas as pd
from datetime import datetime, timezone, timedelta

st.set_page_config(page_title="会員専用AIアプリ", page_icon="🔐", layout="centered")

JST = timezone(timedelta(hours=9))
ADMIN_EMAIL = st.secrets.get("ADMIN_EMAIL", "")
ALLOWED_EMAILS = st.secrets.get("ALLOWED_EMAILS", [])

# アクセスログ記録用（簡易メモリ保持）
@st.cache_resource
def get_logs():
    return []

logs = get_logs()

def add_log(email: str, name: str, action: str):
    now = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")
    logs.append({"日時(JST)": now, "ユーザー名": name, "GitHubメール": email, "操作": action})

# ==========================================
# 1. 未ログイン時：GitHub認証画面へ誘導
# ==========================================
if not st.user.is_logged_in:
    st.title("🔐 GitHubアカウント認証")
    st.write("このアプリを利用するには、GitHubアカウント（ID・パスワード）でのログインが必要です。")
    
    with st.container(border=True):
        st.caption("※ボタンを押すとGitHubの公式ログイン画面へ移動します。")
        if st.button("🐙 GitHubのID・パスワードでログイン", type="primary", use_container_width=True):
            st.login("github")
    
    st.stop()  # ログイン完了までこれより下のコードは実行しない

# ==========================================
# 2. ログイン済み：権限チェック（作成者 vs 一般利用者 vs 未許可）
# ==========================================
user_email = st.user.get("email", "")
user_name = st.user.get("name", "GitHubユーザー")

# 許可リスト（ALLOWED_EMAILS）が設定されている場合、リスト外のアカウントをブロック
if ALLOWED_EMAILS and (user_email not in ALLOWED_EMAILS) and (user_email != ADMIN_EMAIL):
    st.error("⛔ このGitHubアカウントには本アプリの利用権限がありません。")
    st.caption(f"ログイン中のアカウント: {user_email}")
    if st.button("別のGitHubアカウントでログインし直す"):
        st.logout()
    st.stop()

# 初回アクセス時のログインログ記録
if "login_recorded" not in st.session_state:
    add_log(user_email, user_name, "GitHubログイン成功")
    st.session_state.login_recorded = True

# ==========================================
# 3. ヘッダー表示（ログアウトボタン）
# ==========================================
col1, col2 = st.columns([3, 1])
with col1:
    role_label = "👑 作成者（管理者）" if user_email == ADMIN_EMAIL else "👤 認証済みユーザー"
    st.caption(f"{role_label}：**{user_name}**")
with col2:
    if st.button("ログアウト", use_container_width=True):
        add_log(user_email, user_name, "ログアウト")
        st.session_state.pop("login_recorded", None)
        st.logout()

# ==========================================
# 4. 作成者（管理者）だけに表示される管理・アクセス解析パネル
# ==========================================
if user_email == ADMIN_EMAIL and ADMIN_EMAIL != "":
    with st.expander("🛠️ 【作成者専用】アクセス解析・メンテナンス管理", expanded=False):
        st.success("作成者アカウントとして認証されています。")
        
        if logs:
            df_logs = pd.DataFrame(logs)
            m1, m2 = st.columns(2)
            m1.metric("総アクセス・操作数", f"{len(df_logs)} 回")
            m2.metric("ユニーク利用者数", f"{df_logs['GitHubメール'].nunique()} 名")
            
            st.dataframe(df_logs.iloc[::-1], use_container_width=True, hide_index=True)
            
            csv = df_logs.to_csv(index=False).encode("utf-8-sig")
            st.download_button("📥 アクセス解析ログをCSV保存", csv, "github_access_logs.csv", "text/csv")
        else:
            st.info("まだアクセス履歴はありません。")

# ------------------------------------------
# ここから下に、メインアプリ（NISA解説やベトナム語AI）のコードを配置します
# ------------------------------------------

# メールアドレスが空の場合に備えて、GitHubのユーザーID（preferred_username）も併用する安全策
github_id = st.user.get("preferred_username") or st.user.get("email", "")
