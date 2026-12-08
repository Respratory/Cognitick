import streamlit as st
import sqlite3
import hashlib
import secrets
import time
from datetime import datetime, date, timedelta
from pathlib import Path
import pandas as pd
import altair as alt


DB_PATH = Path(__file__).with_name("cognitick.db")
st.set_page_config(page_title="CogniTick", page_icon="cognitick-logo.png", layout="centered")


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800;900&display=swap');
:root { --pink:#EFAFC2; --pink2:#F7D5E0; --deep:#A93663; --green:#A9CF62;
        --green-dark:#769B36; --ink:#633348; --muted:#987486; --white:#FFFDFE; }
html, body, [class*="css"] { font-family:'Nunito',sans-serif; }
.stApp { background:linear-gradient(180deg,#F7D5E0 0%,#EFAFC2 55%,#F7D5E0 100%); color:var(--ink); }
.block-container { max-width:900px; padding-top:1.1rem; padding-bottom:5.5rem; }
h1,h2,h3 { color:var(--deep); font-weight:900; }
.brand { display:flex; align-items:center; gap:10px; color:var(--deep); font-size:27px; font-weight:900; letter-spacing:-.7px; }
.brand-icon { width:43px; height:43px; display:inline-flex; align-items:center; justify-content:center;
  background:#FBE0E9; border-radius:15px; font-size:25px; }
.tagline { color:var(--muted); font-size:13px; margin-top:-5px; }
.top-card { background:var(--pink2); border:1.5px solid #F2C1D1; border-radius:22px;
  padding:17px 19px; margin:12px 0 16px; }
.soft-card { background:#FFFFFF; border:1.5px solid #F3D4DE; border-radius:20px;
  padding:17px; box-shadow:0 5px 18px rgba(169,54,99,.055); }
.timer-card { background:#FFFFFF; border:1.5px solid #F0C7D5; border-radius:23px;
  padding:18px 12px 15px; text-align:center; box-shadow:0 5px 18px rgba(169,54,99,.06); }
.timer-label { color:var(--deep); font-size:15px; font-weight:900; }
.timer-ring { width:174px; height:174px; border-radius:50%; margin:13px auto 9px;
  display:flex; flex-direction:column; justify-content:center; align-items:center;
  background:conic-gradient(#E98BA9 0deg,#F8DCE5 300deg,#F8DCE5 360deg);
  position:relative; }
.timer-ring:before { content:''; position:absolute; inset:10px; background:#FFFDFE; border-radius:50%; }
.timer-time { position:relative; z-index:1; color:var(--deep); font-size:36px; font-weight:900; line-height:1.1; }
.timer-caption { position:relative; z-index:1; color:var(--muted); font-size:11px; font-weight:800; }
.timer-ring.break { background:conic-gradient(#A9CF62 0deg,#E7F1D4 300deg,#E7F1D4 360deg); }
.timer-ring.break .timer-time { color:#6F9136; }
.section-title { color:var(--deep); font-size:19px; font-weight:900; margin:14px 0 8px; }
.metric-box { background:#FFF; border:1.5px solid #F2D1DC; border-radius:17px; padding:13px; min-height:84px; }
.metric-value { color:var(--deep); font-size:24px; font-weight:900; }
.metric-label { color:var(--muted); font-size:11px; font-weight:800; }
div.stButton > button { border-radius:14px; min-height:40px; font-weight:900; border:1px solid #EBC3D1; color:var(--deep); background:#FFF7FA; }
div.stButton > button[kind="primary"] { background:var(--green); border-color:var(--green); color:#fff; }
div.stButton > button:hover { border-color:var(--deep); color:var(--deep); }
.stTextInput input, .stSelectbox div[data-baseweb="select"], .stNumberInput input { border-radius:12px !important; }
div[data-testid="stTabs"] button { font-weight:900; }
div[data-testid="stAlert"] { border-radius:14px; }
.nav-caption { text-align:center; color:var(--muted); font-size:11px; margin-top:-7px; }
@media (max-width:600px) {
 .block-container { padding-left: .8rem; padding-right: .8rem; }
 .timer-ring { width:145px; height:145px; }
 .timer-time { font-size:30px; }
 .timer-card { padding:14px 5px; }
 .brand { font-size:23px; }
}
</style>
""", unsafe_allow_html=True)



def connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          user_id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, salt TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS subjects(
          subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL, subject_name TEXT NOT NULL,
          UNIQUE(user_id,subject_name));
        CREATE TABLE IF NOT EXISTS sessions(
          session_id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL, subject_id INTEGER NOT NULL,
          session_date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
          focus_duration INTEGER NOT NULL, break_duration INTEGER NOT NULL DEFAULT 5,
          session_status TEXT NOT NULL DEFAULT 'Completed');
        """)

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()

def create_account(username, password):
    salt = secrets.token_hex(16)
    try:
        with connect() as con:
            cur = con.execute("INSERT INTO users(username,password_hash,salt) VALUES(?,?,?)",
                              (username, password_hash(password, salt), salt))
            con.execute("INSERT INTO subjects(user_id,subject_name) VALUES(?,?)",
                        (cur.lastrowid, "General Study"))
        return True, "Account created! You can now log in."
    except sqlite3.IntegrityError:
        return False, "That username is already taken."

def authenticate(username, password):
    with connect() as con:
        user = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if user and secrets.compare_digest(user["password_hash"], password_hash(password, user["salt"])):
        return dict(user)
    return None

def subjects_for(uid):
    with connect() as con:
        return con.execute("SELECT * FROM subjects WHERE user_id=? ORDER BY subject_name", (uid,)).fetchall()

def add_subject(uid, name):
    try:
        with connect() as con:
            con.execute("INSERT INTO subjects(user_id,subject_name) VALUES(?,?)", (uid, name.strip()))
        return True
    except sqlite3.IntegrityError:
        return False

def all_sessions(uid):
    with connect() as con:
        rows = con.execute("""SELECT s.*, sub.subject_name FROM sessions s
          JOIN subjects sub ON sub.subject_id=s.subject_id
          WHERE s.user_id=? ORDER BY s.start_time DESC""", (uid,)).fetchall()
    df = pd.DataFrame([dict(x) for x in rows])
    if not df.empty:
        df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    return df

def record_session(uid, sid, started, ended, focus, rest, status="Completed"):
    with connect() as con:
        con.execute("""INSERT INTO sessions(user_id,subject_id,session_date,start_time,end_time,
          focus_duration,break_duration,session_status) VALUES(?,?,?,?,?,?,?,?)""",
          (uid, sid, started.date().isoformat(), started.isoformat(timespec="seconds"),
           ended.isoformat(timespec="seconds"), int(focus), int(rest), status))



init_db()
defaults = {
    "user": None, "page": "Home", "focus_total": 25, "break_total": 5,
    "focus_left": 25*60, "break_left": 5*60, "focus_running": False,
    "break_running": False, "focus_tick": time.time(), "break_tick": time.time(),
    "focus_started": None, "timer_subject": None, "notice": None
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

def tick_timer(which):
    running_key = f"{which}_running"
    left_key = f"{which}_left"
    tick_key = f"{which}_tick"
    if st.session_state[running_key]:
        now = time.time()
        elapsed = int(now - st.session_state[tick_key])
        if elapsed > 0:
            st.session_state[left_key] = max(0, st.session_state[left_key] - elapsed)
            st.session_state[tick_key] = now
        if st.session_state[left_key] <= 0:
            st.session_state[running_key] = False
            if which == "focus" and st.session_state.focus_started and st.session_state.timer_subject:
                end = datetime.now()
                record_session(st.session_state.user["user_id"], st.session_state.timer_subject,
                               st.session_state.focus_started, end, st.session_state.focus_total,
                               st.session_state.break_total)
                st.session_state.focus_started = None
                st.session_state.notice = "Focus session completed and saved to your history!"
            elif which == "break":
                st.session_state.notice = "Break finished. Time to focus again!"
            st.session_state[left_key] = st.session_state[f"{which}_total"] * 60

def header():
    st.markdown("<div class='brand'><span class='brand-icon'></span> CogniTick</div>"
                "<div class='tagline'>Small steps make big progress.</div>", unsafe_allow_html=True)

def login_view():
    st.markdown("<div style='height:5vh'></div>", unsafe_allow_html=True)
    _, center, _ = st.columns([.5, 2, .5])
    with center:
        LOGO_PATH = Path(__file__).parent / "cognitick-logo.png"
        if LOGO_PATH.exists():
            st.image(str(LOGO_PATH), width=120)
        else:
            st.error("logo not found")
            st.write("files inside the folder:")
            st.write([file.name for file in LOGO_PATH.parent.iterdir()])
        st.markdown("<div style='text-align:center;font-size:64px'></div>", unsafe_allow_html=True)
        st.markdown("<h1 style='text-align:center;margin-bottom:0'>CogniTick</h1>"
                    "<p style='text-align:center;color:#987486'>Your little space for focused studying</p>",
                    unsafe_allow_html=True)
        login_tab, signup_tab = st.tabs(["LOG IN", "CREATE ACCOUNT"])
        with login_tab:
            with st.form("login"):
                username = st.text_input("Username", placeholder="Enter your username")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                submitted = st.form_submit_button("LOG IN", type="primary", use_container_width=True)
            if submitted:
                user = authenticate(username.strip(), password)
                if user:
                    st.session_state.user = user
                    st.session_state.page = "Home"
                    st.rerun()
                st.error("Incorrect username or password.")
        with signup_tab:
            with st.form("signup"):
                username = st.text_input("Create username", key="signup_user")
                password = st.text_input("Create password", type="password", key="signup_pass")
                confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("CREATE ACCOUNT", type="primary", use_container_width=True)
            if submitted:
                if len(username.strip()) < 3 or len(password) < 4:
                    st.error("Use at least 3 characters for username and 4 for password.")
                elif password != confirm:
                    st.error("Passwords do not match.")
                else:
                    ok, msg = create_account(username.strip(), password)
                    (st.success if ok else st.error)(msg)

def timer_card(which, label, caption, subject_id=None):
    left = st.session_state[f"{which}_left"]
    mins, secs = divmod(left, 60)
    total = st.session_state[f"{which}_total"] * 60
    progress = max(0, min(1, left / total if total else 0))
    # Visual ring is a static styled ring; the digital countdown is live.
    ring_class = "timer-ring break" if which == "break" else "timer-ring"
    st.markdown(f"""
      <div class="timer-card">
        <div class="timer-label">{label}</div>
        <div class="{ring_class}">
          <div class="timer-time">{mins:02d}:{secs:02d}</div>
          <div class="timer-caption">{caption}</div>
        </div>
      </div>""", unsafe_allow_html=True)
    a, b, c = st.columns(3)
    with a:
        if st.button("▶ Start", key=f"{which}_start", type="primary",
                     disabled=st.session_state[f"{which}_running"], use_container_width=True):
            st.session_state[f"{which}_running"] = True
            st.session_state[f"{which}_tick"] = time.time()
            if which == "focus":
                st.session_state.focus_started = datetime.now()
                st.session_state.timer_subject = subject_id
            st.rerun()
    with b:
        if st.button("Ⅱ Pause", key=f"{which}_pause",
                     disabled=not st.session_state[f"{which}_running"], use_container_width=True):
            st.session_state[f"{which}_running"] = False
            st.rerun()
    with c:
        if st.button("↻ Reset", key=f"{which}_reset", use_container_width=True):
            st.session_state[f"{which}_running"] = False
            st.session_state[f"{which}_left"] = total
            if which == "focus":
                st.session_state.focus_started = None
            st.rerun()

def home_page(uid):
    st.markdown("<div class='top-card'><b>Hey there, study buddy! 🌷</b><br>"
                "<span style='color:#987486'>Ready to make today count?</span></div>",
                unsafe_allow_html=True)
    subjects = subjects_for(uid)
    if not subjects:
        st.info("Add a subject before starting a focus session.")
        return
    options = {x["subject_name"]: x["subject_id"] for x in subjects}
    left, right = st.columns([4, 1])
    with left:
        selected = st.selectbox("📚 SUBJECT", list(options), label_visibility="visible")
    with right:
        st.write("")
        if st.button("＋ Add", use_container_width=True):
            st.session_state.show_add_subject = True
    if st.session_state.get("show_add_subject", False):
        with st.form("add_subject_form"):
            new_name = st.text_input("New subject name")
            save = st.form_submit_button("Save subject")
        if save:
            if new_name.strip() and add_subject(uid, new_name):
                st.session_state.show_add_subject = False
                st.rerun()
            else:
                st.warning("Enter a new subject name.")
    st.markdown("<div class='section-title'>Your study timers ⏰</div>", unsafe_allow_html=True)
    focus_col, break_col = st.columns(2, gap="medium")
    with focus_col:
        timer_card("focus", "FOCUS TIME", "Stay focused", options[selected])
    with break_col:
        timer_card("break", "BREAK TIME", "Take a breather")
    if st.session_state.notice:
        st.success(st.session_state.notice)
        st.session_state.notice = None
    df = all_sessions(uid)
    today_df = df[(df.session_date == date.today()) & (df.session_status == "Completed")] if not df.empty else df
    minutes = int(today_df.focus_duration.sum()) if not today_df.empty else 0
    st.markdown("<div class='section-title'>Today's Summary 🌱</div>", unsafe_allow_html=True)
    x, y = st.columns(2)
    with x:
        st.markdown(f"<div class='metric-box'><div class='metric-value'>{minutes//60}h {minutes%60}m</div>"
                    "<div class='metric-label'>TOTAL FOCUS TIME</div></div>", unsafe_allow_html=True)
    with y:
        st.markdown(f"<div class='metric-box'><div class='metric-value'>{len(today_df)}</div>"
                    "<div class='metric-label'>SESSIONS COMPLETED</div></div>", unsafe_allow_html=True)

def stats_page(uid):
    st.markdown("<h2>Study Statistics 📊</h2><p style='color:#987486'>A little progress every day adds up.</p>",
                unsafe_allow_html=True)
    df = all_sessions(uid)
    done = df[df.session_status == "Completed"].copy() if not df.empty else df
    today = date.today()
    today_df = done[done.session_date == today] if not done.empty else done
    week_start = today - timedelta(days=today.weekday())
    week_df = done[done.session_date >= week_start] if not done.empty else done
    total_today = int(today_df.focus_duration.sum()) if not today_df.empty else 0
    total_week = int(week_df.focus_duration.sum()) if not week_df.empty else 0
    average = round(done.focus_duration.mean()) if not done.empty else 0
    active_days = set(done.session_date.tolist()) if not done.empty else set()
    cursor = today if today in active_days else today - timedelta(days=1)
    streak = 0
    while cursor in active_days:
        streak += 1
        cursor -= timedelta(days=1)
    metrics = [(f"{total_today//60}h {total_today%60}m", "TODAY'S FOCUS"),
               (str(len(today_df)), "SESSIONS TODAY"),
               (f"{streak} days", "STUDY STREAK"),
               (f"{total_week//60}h {total_week%60}m", "THIS WEEK")]
    cols = st.columns(2)
    for col, (value, label) in zip(cols * 2, metrics):
        col.markdown(f"<div class='metric-box'><div class='metric-value'>{value}</div>"
                     f"<div class='metric-label'>{label}</div></div>", unsafe_allow_html=True)
    st.markdown("<div class='section-title'>Focus Time Distribution</div>", unsafe_allow_html=True)
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    chart_df = pd.DataFrame({"Day": days})
    if not done.empty:
        totals = done.groupby("session_date").focus_duration.sum()
        chart_df["Focus minutes"] = chart_df.Day.map(totals).fillna(0)
    else:
        chart_df["Focus minutes"] = 0
    chart = alt.Chart(chart_df).mark_bar(color="#E98BA9", cornerRadiusTopLeft=7,
            cornerRadiusTopRight=7).encode(
        x=alt.X("Day:T", axis=alt.Axis(format="%a", title=None)),
        y=alt.Y("Focus minutes:Q", title="Minutes"),
        tooltip=["Day:T", "Focus minutes:Q"]).properties(height=220)
    st.altair_chart(chart, use_container_width=True)
    st.markdown("<div class='section-title'>Study Insights 💡</div>", unsafe_allow_html=True)
    if not done.empty:
        by_subject = done.groupby("subject_name", as_index=False).focus_duration.sum()
        by_subject = by_subject.sort_values("focus_duration", ascending=False)
        st.bar_chart(by_subject.set_index("subject_name"))
        st.info(f"Most studied subject: **{by_subject.iloc[0].subject_name}**")
        st.metric("Average session length", f"{average} minutes")
        heat = done.groupby("session_date", as_index=False).focus_duration.sum()
        heat["Day"] = pd.to_datetime(heat.session_date.astype(str)).dt.day_name()
        heat["Week"] = pd.to_datetime(heat.session_date.astype(str)).dt.to_period("W").astype(str)
        heat_chart = alt.Chart(heat).mark_rect(cornerRadius=4).encode(
            x=alt.X("Week:O", title="Week"),
            y=alt.Y("Day:O", sort=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"], title=None),
            color=alt.Color("focus_duration:Q", title="Minutes", scale=alt.Scale(scheme="reds")),
            tooltip=["session_date:T","focus_duration:Q"]).properties(height=180)
        st.markdown("**Productivity heatmap**")
        st.altair_chart(heat_chart, use_container_width=True)
    else:
        st.caption("Complete a focus session to unlock your study insights and charts.")

def history_page(uid):
    st.markdown("<h2>Session History 📋</h2><p style='color:#987486'>Your effort, one session at a time.</p>",
                unsafe_allow_html=True)
    df = all_sessions(uid)
    with st.expander("＋ Add a session manually"):
        subjects = subjects_for(uid)
        choices = {x["subject_name"]: x["subject_id"] for x in subjects}
        with st.form("manual_session"):
            subject = st.selectbox("Subject", list(choices))
            day = st.date_input("Date", date.today())
            start_time = st.time_input("Start time", datetime.now().time().replace(second=0, microsecond=0))
            duration = st.number_input("Focus duration (minutes)", 1, 1440, 25)
            status = st.selectbox("Status", ["Completed", "Cancelled"])
            submit = st.form_submit_button("Save session", type="primary")
        if submit:
            start = datetime.combine(day, start_time)
            record_session(uid, choices[subject], start, start + timedelta(minutes=int(duration)),
                           int(duration), st.session_state.break_total, status)
            st.success("Session saved.")
            st.rerun()
    if df.empty:
        st.info("No sessions yet. Your completed focus sessions will appear here.")
        return
    display = df.copy()
    display["Date"] = display.session_date.astype(str)
    display["Start time"] = pd.to_datetime(display.start_time).dt.strftime("%b %d, %Y · %I:%M %p")
    display = display.rename(columns={"subject_name":"Subject","focus_duration":"Focus (min)",
                                      "break_duration":"Break (min)","session_status":"Status"})
    st.dataframe(display[["Subject","Date","Start time","Focus (min)","Break (min)","Status"]],
                 use_container_width=True, hide_index=True)
    st.markdown("**Update session status**")
    records = {f"#{r.session_id} · {r.subject_name} · {r.session_date}": r.session_id
               for r in df.itertuples()}
    chosen = st.selectbox("Choose session", list(records))
    new_status = st.selectbox("New status", ["Completed", "Cancelled"])
    if st.button("Update status", type="primary"):
        with connect() as con:
            con.execute("UPDATE sessions SET session_status=? WHERE session_id=? AND user_id=?",
                        (new_status, records[chosen], uid))
        st.success("Status updated.")
        st.rerun()

def settings_page():
    st.markdown("<h2>Settings ⚙️</h2><p style='color:#987486'>Make your study space yours.</p>",
                unsafe_allow_html=True)
    st.markdown("<div class='section-title'>Timer durations</div>", unsafe_allow_html=True)
    focus = st.number_input("Focus time (minutes)", 1, 180, int(st.session_state.focus_total))
    rest = st.number_input("Break time (minutes)", 1, 60, int(st.session_state.break_total))
    if st.button("Save timer settings", type="primary"):
        st.session_state.focus_total = int(focus)
        st.session_state.break_total = int(rest)
        st.session_state.focus_left = int(focus) * 60
        st.session_state.break_left = int(rest) * 60
        st.success("Timer settings saved.")
    st.markdown("<div class='section-title'>Account</div>", unsafe_allow_html=True)
    st.write(f"Signed in as **{st.session_state.user['username']}**")
    st.caption("Your account and study records are stored in the local SQLite database beside app.py.")
    if st.button("Log out"):
        st.session_state.user = None
        st.session_state.focus_running = False
        st.session_state.break_running = False
        st.rerun()


 
if st.session_state.user is None:
    header()
    login_view()
else:
    uid = st.session_state.user["user_id"]
    header()
    st.markdown(f"<div style='text-align:right;color:#987486;font-size:12px'>Hi, {st.session_state.user['username']}! 🌼</div>",
                unsafe_allow_html=True)
    # Tick both clocks. The running timer triggers a one-second rerun below.
    tick_timer("focus")
    tick_timer("break")
    pages = ["Home", "Stats", "History", "Settings"]
    current = st.session_state.page if st.session_state.page in pages else "Home"
    selected_page = st.radio("Navigation", pages, index=pages.index(current),
                             horizontal=True, label_visibility="collapsed")
    if selected_page != st.session_state.page:
        st.session_state.page = selected_page
        st.rerun()
    st.divider()
    if selected_page == "Home":
        home_page(uid)
    elif selected_page == "Stats":
        stats_page(uid)
    elif selected_page == "History":
        history_page(uid)
    else:
        settings_page()
    if st.session_state.focus_running or st.session_state.break_running:
        time.sleep(1)
        st.rerun()
