import os
import json
import xml.etree.ElementTree as ET
import base64
import time
import secrets

def get_or_create_cron_key():
    key_file = ".cron_secret_key"
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as f:
            saved_key = f.read().strip()
            if saved_key:
                return saved_key
    new_key = secrets.token_hex(16)
    with open(key_file, "w", encoding="utf-8") as f:
        f.write(new_key)
    return new_key

def normalize_greek(text):
    if not text:
        return ""
    replacements = {
        'Ά': 'Α', 'Έ': 'Ε', 'Ή': 'Η', 'Ί': 'Ι', 'Ό': 'Ο', 'Ύ': 'Υ', 'Ώ': 'Ω',
        'Ϊ': 'Ι', 'Ϋ': 'Υ'
    }
    res = " ".join(text.strip().upper().split())
    for k, v in replacements.items():
        res = res.replace(k, v)
    return res

def get_real_times(hours_count):
    default_times_raw = [
        {"id": 1, "start": "08:10", "end": "08:55"},
        {"id": 2, "start": "08:55", "end": "09:40"},
        {"id": 3, "start": "09:50", "end": "10:30"},
        {"id": 4, "start": "10:40", "end": "11:20"},
        {"id": 5, "start": "11:20", "end": "12:00"},
        {"id": 6, "start": "12:15", "end": "12:55"},
        {"id": 7, "start": "13:10", "end": "13:50"},
        {"id": 8, "start": "13:55", "end": "14:35"},
        {"id": 9, "start": "14:35", "end": "15:15"}
    ]

    print(f"\nΒρέθηκαν {hours_count} διδακτικές ώρες.")
    print("Το προεπιλεγμένο ωράριο είναι το εξής:")
    for dt in default_times_raw[:hours_count]:
        print(f"  {dt['id']}η ώρα: {dt['start']} - {dt['end']}")

    choice = input("\nΘέλεις να χρησιμοποιήσεις αυτό το ωράριο; (Ν/ο) [Enter για Ναι]: ").strip().lower()
    time_slots_raw = []

    if choice in ['o', 'ο', 'οχι', 'όχι', 'no', 'n']:
        print("\n--- Χειροκίνητη Εισαγωγή ---")
        for i in range(1, hours_count + 1):
            while True:
                start_time = input(f"Ώρα ΕΝΑΡΞΗΣ για την {i}η ώρα (ΩΩ:ΛΛ): ")
                if len(start_time) == 5 and ":" in start_time:
                    break
                print("Λάθος μορφή. Δώσε π.χ. 08:10")
            while True:
                end_time = input(f"Ώρα ΛΗΞΗΣ για την {i}η ώρα (ΩΩ:ΛΛ): ")
                if len(end_time) == 5 and ":" in end_time:
                    break
                print("Λάθος μορφή.")
            time_slots_raw.append({"id": i, "start": start_time, "end": end_time})
    else:
        time_slots_raw = default_times_raw[:hours_count]

    time_slots = []
    previous_end = None
    for slot in time_slots_raw:
        is_break = False
        if previous_end and previous_end != slot["start"]:
            is_break = True
        time_slots.append({
            "id": slot["id"],
            "start": slot["start"],
            "end": slot["end"],
            "has_break_before": is_break,
            "break_start": previous_end if is_break else None,
            "break_end": slot["start"] if is_break else None
        })
        previous_end = slot["end"]

    return time_slots

def parse_both_files(fet_path, xml_path):
    fet_tree = ET.parse(fet_path)
    fet_root = fet_tree.getroot()

    days_map = {}
    day_idx = 1
    for day in fet_root.findall('.//Day/Name'):
        if day.text not in days_map:
            days_map[day.text] = day_idx
            day_idx += 1

    hours_map = {}
    hour_idx = 1
    for hour in fet_root.findall('.//Hour/Name'):
        try:
            h_val = int(hour.text)
            hours_map[hour.text] = h_val
        except ValueError:
            hours_map[hour.text] = hour_idx
        hour_idx += 1

    if not days_map:
        days_map = {'ΔΕΥΤΕΡΑ': 1, 'ΤΡΙΤΗ': 2, 'ΤΕΤΑΡΤΗ': 3, 'ΠΕΜΠΤΗ': 4, 'ΠΑΡΑΣΚΕΥΗ': 5}
    if not hours_map:
        for i in range(1, 10): hours_map[str(i)] = i

    activities_info = {}
    for act in fet_root.findall('.//Activity'):
        act_id_elem = act.find('Id')
        if act_id_elem is None or not act_id_elem.text: continue
        act_id = act_id_elem.text

        duration = 1
        dur_elem = act.find('Duration')
        if dur_elem is not None and dur_elem.text:
            duration = int(dur_elem.text)

        teachers = [t.text for t in act.findall('Teacher') if t.text]
        subject_elem = act.find('Subject')
        subject = subject_elem.text if subject_elem is not None else ""
        students = [s.text for s in act.findall('Students') if s.text]

        activities_info[act_id] = {
            'teachers': teachers,
            'subject': subject,
            'students': students,
            'duration': duration,
            'day_text': None,
            'hour_text': None,
            'room': ""
        }

    xml_tree = ET.parse(xml_path)
    xml_root = xml_tree.getroot()

    for act_time in xml_root.findall('.//Activity'):
        act_id = act_time.find('Id').text
        day_text = act_time.find('Day').text
        hour_text = act_time.find('Hour').text
        room_elem = act_time.find('Room')
        room_text = room_elem.text if room_elem is not None and room_elem.text else ""

        if act_id in activities_info:
            activities_info[act_id]['day_text'] = day_text
            activities_info[act_id]['hour_text'] = hour_text
            activities_info[act_id]['room'] = room_text

    schedule_data = {}

    for act_id, act in activities_info.items():
        if act['day_text'] and act['hour_text']:
            day_val = days_map.get(act['day_text'], 1)
            hour_val = hours_map.get(act['hour_text'], 1)

            for teacher in act['teachers']:
                if teacher not in schedule_data:
                    schedule_data[teacher] = {1:[], 2:[], 3:[], 4:[], 5:[]}

                for d in range(act['duration']):
                    schedule_data[teacher][day_val].append({
                        "hour": hour_val + d,
                        "subject": act['subject'],
                        "room": act['room'],
                        "students": ", ".join(act['students'])
                    })

    return schedule_data, len(hours_map), days_map

def parse_duties_file(duties_path, time_slots, schedule_data, days_map):
    duties_tree = ET.parse(duties_path)
    duties_root = duties_tree.getroot()

    periods = [
        p.text.strip()
        for p in duties_root.findall('.//Periods/Period')
        if p.text and p.text.strip()
    ]
    period_to_idx = {p: idx for idx, p in enumerate(periods)}

    break_slot_ids = [slot["id"] for slot in time_slots if slot.get("has_break_before")]

    norm_days_map = {
        'ΔΕΥΤΕΡΑ': 1,
        'ΤΡΙΤΗ': 2,
        'ΤΕΤΑΡΤΗ': 3,
        'ΠΕΜΠΤΗ': 4,
        'ΠΑΡΑΣΚΕΥΗ': 5
    }
    for k, v in days_map.items():
        norm_days_map[normalize_greek(k)] = v

    norm_teacher_map = {normalize_greek(t): t for t in schedule_data.keys()}
    duties_data = {}

    def ensure_teacher_day(teacher_name, day_int):
        if teacher_name not in duties_data:
            duties_data[teacher_name] = {
                str(d): {"before": [], "breaks": {}, "after": []}
                for d in range(1, 6)
            }
        return duties_data[teacher_name][str(day_int)]

    for duty in duties_root.findall('.//Assignments/Duty'):
        day_elem = duty.find('Day')
        period_elem = duty.find('Period')
        loc_elem = duty.find('Location')
        teacher_elem = duty.find('Teacher')

        if any(e is None or not e.text for e in (day_elem, period_elem, loc_elem, teacher_elem)):
            continue

        day_str = normalize_greek(day_elem.text)
        period_str = period_elem.text.strip()
        location_str = loc_elem.text.strip()
        teacher_raw = " ".join(teacher_elem.text.strip().split())
        norm_t = normalize_greek(teacher_raw)

        day_val = norm_days_map.get(day_str)
        if not day_val or day_val < 1 or day_val > 5:
            continue

        if period_str not in period_to_idx:
            continue
        p_idx = period_to_idx[period_str]

        if norm_t in norm_teacher_map:
            teacher_name = norm_teacher_map[norm_t]
        else:
            teacher_name = teacher_raw
            norm_teacher_map[norm_t] = teacher_name
            schedule_data[teacher_name] = {1: [], 2: [], 3: [], 4: [], 5: []}

        day_bucket = ensure_teacher_day(teacher_name, day_val)

        if p_idx == 0:
            existing = next((x for x in day_bucket["before"] if x["period"] == period_str), None)
            if existing:
                if location_str not in existing["location"]:
                    existing["location"] += " / " + location_str
            else:
                day_bucket["before"].append({"period": period_str, "location": location_str})

        elif 1 <= p_idx <= len(break_slot_ids):
            target_slot_key = str(break_slot_ids[p_idx - 1])
            if target_slot_key in day_bucket["breaks"]:
                if location_str not in day_bucket["breaks"][target_slot_key]["location"]:
                    day_bucket["breaks"][target_slot_key]["location"] += " / " + location_str
            else:
                day_bucket["breaks"][target_slot_key] = {
                    "period": period_str,
                    "location": location_str
                }
        else:
            existing = next((x for x in day_bucket["after"] if x["period"] == period_str), None)
            if existing:
                if location_str not in existing["location"]:
                    existing["location"] += " / " + location_str
            else:
                day_bucket["after"].append({"period": period_str, "location": location_str})

    return duties_data

def create_pwa_folder(schedule_data, time_slots, duties_data, use_notifications, show_rooms, show_subjects):
    folder_name = "timetable_app"
    if not os.path.exists(folder_name):
        os.makedirs(folder_name)

    version = int(time.time())
    cron_key = get_or_create_cron_key() if use_notifications else ""

    app_config = {
        "useNotifications": use_notifications,
        "showRooms": show_rooms,
        "showSubjects": show_subjects
    }

    # 1. data.js & data.json
    with open(f"{folder_name}/data.js", "w", encoding="utf-8") as f:
        f.write(f"window.appConfig = {json.dumps(app_config, ensure_ascii=False)};\n")
        f.write(f"window.timeSlots = {json.dumps(time_slots, ensure_ascii=False)};\n")
        f.write(f"window.scheduleData = {json.dumps(schedule_data, ensure_ascii=False)};\n")
        f.write(f"window.dutiesData = {json.dumps(duties_data, ensure_ascii=False)};\n")

    with open(f"{folder_name}/data.json", "w", encoding="utf-8") as f:
        json.dump({
            "config": app_config,
            "timeSlots": time_slots,
            "scheduleData": schedule_data,
            "dutiesData": duties_data
        }, f, ensure_ascii=False, indent=2)

    # 2. index.html
    notify_html = ""
    if use_notifications:
        notify_html = r"""
            <div class="notify-toggle">
                <label>
                    <input type="checkbox" id="notify-checkbox">
                    Ειδοποιήσεις (Push 5' πριν)
                </label>
                <small id="notify-hint" style="display:block; margin-top:6px; color:#666;">Λαμβάνετε ειδοποίηση 5' πριν το μάθημα ακόμα και με κλειστή οθόνη.</small>
            </div>
        """

    html_content = r"""<!DOCTYPE html>
<html lang="el">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>Πρόγραμμα Σχολείου</title>
    <link rel="stylesheet" href="style.css?v=__VERSION__">
    <link rel="manifest" href="manifest.json">
    <meta name="theme-color" content="#1976d2">
    <meta name="mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
    <link rel="apple-touch-icon" href="icon-192.png">
</head>
<body>
    <div id="overlay" class="overlay"></div>

    <nav id="sidebar" class="sidebar">
        <div class="sidebar-header">
            <h2>Ρυθμίσεις</h2>
        </div>
        <div class="sidebar-content">
            <label for="teacher-select">Επιλογή Καθηγητή:</label>
            <select id="teacher-select">
                <option value="">-- Επιλέξτε --</option>
            </select>

            __NOTIFY_HTML__

            <button id="install-btn" style="display:none; width: 100%; margin-top: 25px; padding: 12px; background-color: #2e7d32; color: white; border: none; border-radius: 8px; font-weight: bold; font-size: 15px; cursor: pointer; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.2);">
                📱 Εγκατάσταση Εφαρμογής
            </button>

            <div class="sidebar-footer">
                <small>Made with ❤️ for teachers</small>
            </div>
        </div>
    </nav>

    <header class="app-header">
        <button id="menu-btn" class="icon-btn">☰</button>
        <h1 id="app-title">Πρόγραμμα</h1>
        <div class="clock" id="live-clock">--:--</div>
    </header>

    <div class="tabs">
        <button id="tab-daily" class="tab active">Ημέρα</button>
        <button id="tab-weekly" class="tab">Εβδομάδα</button>
    </div>

    <main id="view-daily" class="view-section">
        <div class="day-navigation">
            <button id="prev-day" class="nav-btn">❮</button>
            <h2 id="current-day-label">Σήμερα</h2>
            <button id="next-day" class="nav-btn">❯</button>
        </div>
        <div id="schedule-container" class="schedule-container">
            <p class="placeholder">Φόρτωση προγράμματος...</p>
        </div>
    </main>

    <main id="view-weekly" class="view-section" style="display:none;">
        <div class="weekly-container">
            <table class="weekly-table" id="weekly-table"></table>
        </div>
    </main>

    <script src="app.js?v=__VERSION__"></script>
</body>
</html>""".replace("__VERSION__", str(version)).replace("__NOTIFY_HTML__", notify_html)

    with open(f"{folder_name}/index.html", "w", encoding="utf-8") as f:
        f.write(html_content)

    # 3. style.css
    css_content = r"""
    :root { --primary: #1976d2; --primary-dark: #115293; --bg: #f4f7f6; --surface: #ffffff; --text: #333; --grey: #aaa; --break: #fef0cd; }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; -webkit-tap-highlight-color: transparent; }
    body { background-color: var(--bg); color: var(--text); overflow-x: hidden; overscroll-behavior-y: contain; }

    .app-header { background: var(--primary); color: white; display: flex; align-items: center; justify-content: space-between; padding: 15px; box-shadow: 0 2px 5px rgba(0,0,0,0.2); position: sticky; top: 0; z-index: 100; }
    .icon-btn { background: none; border: none; color: white; font-size: 24px; cursor: pointer; margin-right: 15px; }
    #app-title { font-size: 18px; font-weight: 600; flex-grow: 1; margin-left: 10px;}
    .clock { font-size: 14px; font-weight: bold; background: rgba(0,0,0,0.2); padding: 4px 8px; border-radius: 4px; }

    .tabs { display: flex; background: var(--surface); border-bottom: 1px solid #ddd; position: sticky; top: 62px; z-index: 90; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
    .tab { flex: 1; padding: 12px 0; text-align: center; border: none; background: none; font-size: 15px; font-weight: bold; color: #888; cursor: pointer; border-bottom: 3px solid transparent; transition: all 0.2s;}
    .tab.active { color: var(--primary); border-bottom-color: var(--primary); }

    .sidebar { position: fixed; top: 0; left: 0; width: 280px; height: 100%; background: var(--surface); z-index: 1000; transform: translateX(-100%); transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1); box-shadow: 2px 0 5px rgba(0,0,0,0.2); display: flex; flex-direction: column; }
    .sidebar.open { transform: translateX(0); }
    .sidebar-header { background: var(--primary); color: white; padding: 25px 20px; height: 150px; display: flex; align-items: flex-end; }
    .sidebar-content { padding: 20px; flex-grow: 1; }
    .sidebar-content select { width: 100%; padding: 12px; margin-top: 10px; font-size: 16px; border: 1px solid #ccc; border-radius: 8px; background: #fff; }
    .notify-toggle { margin-top: 30px; font-size: 16px; background: #f9f9f9; padding: 15px; border-radius: 8px; }
    .notify-toggle label { display: flex; align-items: center; gap: 10px; font-weight: 500; cursor: pointer;}
    .sidebar-footer { margin-top: auto; padding-top: 20px; color: #888; text-align: center; border-top: 1px solid #eee; }

    .overlay { position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); z-index: 999; display: none; opacity: 0; transition: opacity 0.3s; }
    .overlay.active { display: block; opacity: 1; }

    .day-navigation { display: flex; justify-content: space-between; align-items: center; padding: 15px; background: var(--surface); border-bottom: 1px solid #eee; }
    .nav-btn { background: var(--bg); border: none; font-size: 18px; color: var(--primary); cursor: pointer; padding: 8px 15px; border-radius: 5px; font-weight: bold; }
    #current-day-label { font-size: 16px; font-weight: 600; }
    .schedule-container { padding: 10px; min-height: 80vh; }

    .break-slot { text-align: center; padding: 5px 0; margin: 0 10px 10px 10px; font-size: 12px; color: #856404; background-color: var(--break); border-radius: 20px; display: flex; justify-content: center; align-items: center; gap: 5px; }
    .break-slot::before, .break-slot::after { content: "☕"; }

    .slot { display: flex; background: var(--surface); margin-bottom: 10px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); overflow: hidden; border: 1px solid #eee; }
    .slot-time { background: #e3f2fd; color: var(--primary-dark); padding: 15px 5px; width: 85px; text-align: center; font-weight: bold; font-size: 15px; display: flex; flex-direction: column; justify-content: center; border-right: 1px solid #bbdefb; flex-shrink: 0; word-break: break-word; }
    .slot-time span { font-size: 11px; font-weight: normal; margin-top: 5px; color: #555; }
    .slot-info { padding: 15px; flex-grow: 1; display: flex; flex-direction: column; justify-content: center; }

    .slot-info .main-title { margin-bottom: 2px; font-size: 17px; color: #222; font-weight: bold; }
    .slot-info .room-text { color: var(--primary-dark); font-weight: bold; }
    .slot-info .subject { color: #666; font-size: 13px; font-weight: normal; margin-top: 3px; }

    /* Εφημερία (Daily View - ίδιο πλαίσιο με τις ώρες σε ανοιχτό πορτοκαλί) */
    .slot.duty { background: #fffaf3; border: 1px solid #ffcc80; }
    .slot.duty .slot-time { background: #ffe0b2; color: #e65100; border-right: 1px solid #ffcc80; font-size: 14px; padding: 12px 4px; }
    .slot.duty .slot-time span { color: #7f3900; font-weight: 500; }
    .slot.duty .slot-info .main-title { color: #bf360c; margin-bottom: 0; }

    .slot.past { opacity: 0.6; background: #f9f9f9; }
    .slot.past .slot-time { background: #eee; color: #777; border-right-color: #ddd; }
    .slot.current { border: 2px solid var(--primary); box-shadow: 0 4px 8px rgba(25, 118, 210, 0.2); }
    .slot.current .slot-time { background: var(--primary); color: white; }
    .slot.current .slot-time span { color: #e3f2fd; }

    .slot.empty { opacity: 0.7; background: transparent; box-shadow: none; border: 1px dashed #ccc; }
    .slot.empty .slot-time { background: #f5f5f5; color: #999; border-right: none; }
    .slot.empty .slot-info .main-title { color: #999; font-weight: normal; }

    .placeholder { text-align: center; margin-top: 80px; color: var(--grey); font-size: 16px; padding: 0 20px; }

    /* Weekly View */
    .weekly-container { overflow-x: auto; padding: 10px; background: #fff; min-height: 80vh; }
    .weekly-table { width: 100%; border-collapse: collapse; min-width: 500px; }
    .weekly-table th, .weekly-table td { border: 1px solid #ddd; padding: 8px 4px; text-align: center; vertical-align: middle;}
    .weekly-table th { background: var(--primary); color: white; font-size: 13px; padding: 10px; }
    .weekly-table td.time-col { font-weight: bold; background: #e3f2fd; color: var(--primary-dark); font-size: 13px; width: 45px; }
    .weekly-table td.duty-time-col { font-weight: bold; background: #ffe0b2; color: #e65100; font-size: 11px; width: 45px; }
    .weekly-table td.w-duty-cell { background: #fff3e0; color: #bf360c; font-weight: bold; font-size: 11px; padding: 6px 4px; }
    .w-tmima { font-weight: bold; color: #222; font-size: 14px; display: block; }
    .w-room { font-size: 11px; color: var(--primary-dark); display: block; margin-top: 3px; font-weight: 600; }
    .w-subject { font-size: 11px; color: #666; display: block; margin-top: 2px; }
    .w-empty { color: #ccc; font-size: 12px;}
    """
    with open(f"{folder_name}/style.css", "w", encoding="utf-8") as f:
        f.write(css_content)

    # 4. app.js
    js_content = r"""
    const daysStr = ["Κυριακή", "Δευτέρα", "Τρίτη", "Τετάρτη", "Πέμπτη", "Παρασκευή", "Σάββατο"];
    const weekDaysShort = ["Δευ", "Τρι", "Τετ", "Πεμ", "Παρ"];
    let currentDayIndex = 1;
    let selectedTeacher = localStorage.getItem('teacher') || "";
    let notificationsEnabled = localStorage.getItem('notify') === 'true';
    let swRegisterError = null;

    let appConfig = JSON.parse(localStorage.getItem('cached_appConfig') || '{"useNotifications":true,"showRooms":true,"showSubjects":true}');
    let timeSlots = JSON.parse(localStorage.getItem('cached_timeSlots') || '[]');
    let scheduleData = JSON.parse(localStorage.getItem('cached_scheduleData') || '{}');
    let dutiesData = JSON.parse(localStorage.getItem('cached_dutiesData') || '{}');

    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('overlay');
    const menuBtn = document.getElementById('menu-btn');
    const teacherSelect = document.getElementById('teacher-select');
    const containerDaily = document.getElementById('schedule-container');
    const dayLabel = document.getElementById('current-day-label');
    const clockEl = document.getElementById('live-clock');
    const installBtn = document.getElementById('install-btn');
    const notifyCheckbox = document.getElementById('notify-checkbox');
    const notifyHint = document.getElementById('notify-hint');

    const tabDaily = document.getElementById('tab-daily');
    const tabWeekly = document.getElementById('tab-weekly');
    const viewDaily = document.getElementById('view-daily');
    const viewWeekly = document.getElementById('view-weekly');

    function withTimeout(promise, ms, errorMsg) {
        return Promise.race([
            promise,
            new Promise((_, reject) => setTimeout(() => reject(new Error(errorMsg)), ms))
        ]);
    }

    function urlBase64ToUint8Array(base64String) {
        const padding = '='.repeat((4 - base64String.length % 4) % 4);
        const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
        const rawData = window.atob(base64);
        const outputArray = new Uint8Array(rawData.length);
        for (let i = 0; i < rawData.length; ++i) {
            outputArray[i] = rawData.charCodeAt(i);
        }
        return outputArray;
    }

    async function syncPushSubscription(showFeedback) {
        if (!notifyCheckbox) return;
        if (!selectedTeacher) {
            if (showFeedback) {
                alert("Παρακαλώ επιλέξτε πρώτα καθηγητή από τη λίστα!");
                notifyCheckbox.checked = false;
            }
            return;
        }
        if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
            if (showFeedback) {
                alert("Ο browser σας δεν υποστηρίζει Web Push ειδοποιήσεις (στο iPhone απαιτείται προσθήκη στην αρχική οθόνη).");
                notifyCheckbox.checked = false;
            }
            return;
        }

        try {
            const permission = await Notification.requestPermission();
            if (permission !== 'granted') {
                if (showFeedback) alert("Δεν δόθηκε άδεια ειδοποιήσεων από τον browser.");
                notifyCheckbox.checked = false;
                notificationsEnabled = false;
                localStorage.setItem('notify', 'false');
                return;
            }

            if (notifyHint) notifyHint.textContent = "1/3 Λήψη κλειδιού ασφαλείας...";
            const vapidRes = await withTimeout(
                fetch('subscribe.php?action=vapid&t=' + Date.now()),
                8000,
                "Ο server δεν απάντησε (subscribe.php)."
            );
            const vapidData = await vapidRes.json();
            if (!vapidData.publicKey) throw new Error("Δεν βρέθηκε VAPID public key");

            if (notifyHint) notifyHint.textContent = "2/3 Προετοιμασία Service Worker...";
            if (swRegisterError) {
                throw new Error("Αποτυχία Service Worker: " + swRegisterError);
            }

            let reg = await navigator.serviceWorker.getRegistration();
            if (!reg) {
                reg = await navigator.serviceWorker.register('sw.js');
            }
            reg = await withTimeout(
                navigator.serviceWorker.ready,
                8000,
                "Ο Service Worker δεν ενεργοποιήθηκε (ελέγξτε αν είστε σε HTTPS)."
            );

            if (notifyHint) notifyHint.textContent = "3/3 Εγγραφή συσκευής...";
            let sub = await reg.pushManager.getSubscription();
            if (!sub) {
                sub = await withTimeout(
                    reg.pushManager.subscribe({
                        userVisibleOnly: true,
                        applicationServerKey: urlBase64ToUint8Array(vapidData.publicKey)
                    }),
                    8000,
                    "Η υπηρεσία Push του κινητού (Google/Apple) δεν απάντησε."
                );
            }

            const saveRes = await withTimeout(
                fetch('subscribe.php', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        action: 'subscribe',
                        teacher: selectedTeacher,
                        subscription: sub.toJSON()
                    })
                }),
                8000,
                "Αποτυχία αποθήκευσης στον server."
            );
            const saveData = await saveRes.json();

            if (saveData.status === 'ok') {
                notificationsEnabled = true;
                localStorage.setItem('notify', 'true');
                if (notifyHint) notifyHint.textContent = `Ενεργές για: ${selectedTeacher}`;
                if (showFeedback) {
                    reg.showNotification("Ειδοποιήσεις Ενεργές!", {
                        body: `Θα λαμβάνετε ειδοποίηση 5' πριν το μάθημα (${selectedTeacher}) ακόμα και με κλειστή οθόνη.`,
                        icon: "icon-192.png",
                        vibrate: [200, 100, 200]
                    });
                }
            } else {
                throw new Error(saveData.error || "Σφάλμα αποθήκευσης στον server");
            }
        } catch (err) {
            console.error("Push error:", err);
            if (showFeedback) {
                alert("Σφάλμα: " + err.message);
                notifyCheckbox.checked = false;
            }
            if (notifyHint) notifyHint.textContent = "Σφάλμα: " + err.message;
        }
    }

    async function unsubscribePush() {
        notificationsEnabled = false;
        localStorage.setItem('notify', 'false');
        if (notifyHint) notifyHint.textContent = "Οι ειδοποιήσεις απενεργοποιήθηκαν.";
        try {
            if ('serviceWorker' in navigator) {
                const reg = await navigator.serviceWorker.ready;
                const sub = await reg.pushManager.getSubscription();
                if (sub) {
                    await fetch('subscribe.php', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            action: 'unsubscribe',
                            endpoint: sub.endpoint
                        })
                    });
                    await sub.unsubscribe();
                }
            }
        } catch (e) {}
    }

    if (notifyCheckbox) {
        notifyCheckbox.addEventListener('change', (e) => {
            if (e.target.checked) {
                syncPushSubscription(true);
            } else {
                unsubscribePush();
            }
        });
    }

    function fetchLatestData() {
        return new Promise((resolve) => {
            const oldScript = document.getElementById('dynamic-data-script');
            if (oldScript) oldScript.remove();

            const script = document.createElement('script');
            script.id = 'dynamic-data-script';
            script.src = 'data.js?t=' + Date.now();

            script.onload = () => {
                if (window.timeSlots && window.scheduleData) {
                    const newSlotsStr = JSON.stringify(window.timeSlots);
                    const newDataStr = JSON.stringify(window.scheduleData);
                    const newDutiesStr = JSON.stringify(window.dutiesData || {});
                    const newCfgStr = JSON.stringify(window.appConfig || appConfig);

                    const oldDataStr = localStorage.getItem('cached_scheduleData');
                    const oldSlotsStr = localStorage.getItem('cached_timeSlots');
                    const oldDutiesStr = localStorage.getItem('cached_dutiesData');

                    timeSlots = window.timeSlots;
                    scheduleData = window.scheduleData;
                    dutiesData = window.dutiesData || {};
                    if (window.appConfig) appConfig = window.appConfig;

                    if (newDataStr !== oldDataStr || newSlotsStr !== oldSlotsStr || newDutiesStr !== oldDutiesStr) {
                        localStorage.setItem('cached_timeSlots', newSlotsStr);
                        localStorage.setItem('cached_scheduleData', newDataStr);
                        localStorage.setItem('cached_dutiesData', newDutiesStr);
                        localStorage.setItem('cached_appConfig', newCfgStr);
                        populateTeachers();
                        determineInitialDay();
                        renderSchedule();
                        renderWeeklySchedule();
                    }
                }
                resolve(true);
            };

            script.onerror = () => resolve(false);
            document.head.appendChild(script);
        });
    }

    function populateTeachers() {
        const teachers = Object.keys(scheduleData).sort();
        teacherSelect.innerHTML = '<option value="">-- Επιλέξτε --</option>';
        teachers.forEach(t => {
            const opt = document.createElement('option');
            opt.value = t; opt.textContent = t;
            teacherSelect.appendChild(opt);
        });

        if (teachers.includes(selectedTeacher)) {
            teacherSelect.value = selectedTeacher;
        } else {
            selectedTeacher = "";
        }
    }

    tabDaily.addEventListener('click', () => {
        tabDaily.classList.add('active');
        tabWeekly.classList.remove('active');
        viewDaily.style.display = 'block';
        viewWeekly.style.display = 'none';
    });

    tabWeekly.addEventListener('click', () => {
        tabWeekly.classList.add('active');
        tabDaily.classList.remove('active');
        viewDaily.style.display = 'none';
        viewWeekly.style.display = 'block';
        renderWeeklySchedule();
    });

    let deferredPrompt;
    window.addEventListener('beforeinstallprompt', (e) => {
        e.preventDefault();
        deferredPrompt = e;
        if (installBtn) installBtn.style.display = 'block';
    });

    if (installBtn) {
        installBtn.addEventListener('click', async () => {
            if (deferredPrompt) {
                deferredPrompt.prompt();
                const { outcome } = await deferredPrompt.userChoice;
                if (outcome === 'accepted') installBtn.style.display = 'none';
                deferredPrompt = null;
            }
        });
    }

    function updateClock() {
        const now = new Date();
        clockEl.textContent = now.toLocaleTimeString('el-GR', {hour: '2-digit', minute:'2-digit'});
    }
    setInterval(updateClock, 1000);
    updateClock();

    function init() {
        if (Object.keys(scheduleData).length > 0) {
            populateTeachers();
            determineInitialDay();
            renderSchedule();
            renderWeeklySchedule();
        }

        fetchLatestData();

        if (notifyCheckbox) {
            if (notificationsEnabled && ("Notification" in window) && Notification.permission === "granted") {
                notifyCheckbox.checked = true;
                syncPushSubscription(false);
            } else {
                notificationsEnabled = false;
                localStorage.setItem('notify', 'false');
                notifyCheckbox.checked = false;
            }
        }

        setInterval(renderSchedule, 60000);
        setInterval(fetchLatestData, 300000);
    }

    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            determineInitialDay();
            renderSchedule();
            fetchLatestData();
        }
    });

    function determineInitialDay() {
        const now = new Date();
        let day = now.getDay();
        if (day === 0 || day === 6) { day = 1; }
        else {
            const lastSlot = timeSlots[timeSlots.length - 1];
            if (lastSlot) {
                const [endH, endM] = lastSlot.end.split(':').map(Number);
                const endTime = new Date(now.getFullYear(), now.getMonth(), now.getDate(), endH, endM);
                if (now > endTime) {
                    day = day === 5 ? 1 : day + 1;
                }
            }
        }
        currentDayIndex = day;
    }

    menuBtn.addEventListener('click', () => { sidebar.classList.add('open'); overlay.classList.add('active'); });
    overlay.addEventListener('click', () => { sidebar.classList.remove('open'); overlay.classList.remove('active'); });

    teacherSelect.addEventListener('change', (e) => {
        selectedTeacher = e.target.value;
        localStorage.setItem('teacher', selectedTeacher);
        renderSchedule();
        renderWeeklySchedule();
        if (notificationsEnabled && selectedTeacher) {
            syncPushSubscription(false);
        }
        sidebar.classList.remove('open'); overlay.classList.remove('active');
    });

    document.getElementById('prev-day').addEventListener('click', () => {
        currentDayIndex = currentDayIndex > 1 ? currentDayIndex - 1 : 5;
        renderSchedule();
    });

    document.getElementById('next-day').addEventListener('click', () => {
        currentDayIndex = currentDayIndex < 5 ? currentDayIndex + 1 : 1;
        renderSchedule();
    });

    let touchstartX = 0;
    let touchendX = 0;
    document.getElementById('view-daily').addEventListener('touchstart', e => { touchstartX = e.changedTouches[0].screenX; }, {passive: true});
    document.getElementById('view-daily').addEventListener('touchend', e => {
        touchendX = e.changedTouches[0].screenX;
        if (touchendX < touchstartX - 70) document.getElementById('next-day').click();
        if (touchendX > touchstartX + 70) document.getElementById('prev-day').click();
    });

    function createDutyElement(periodText, locationText) {
        const dutyEl = document.createElement('div');
        dutyEl.className = 'slot duty';
        dutyEl.innerHTML = `
            <div class="slot-time">Εφημερία<span>${periodText}</span></div>
            <div class="slot-info">
                <div class="main-title">${locationText}</div>
            </div>
        `;
        return dutyEl;
    }

    function renderSchedule() {
        if (!selectedTeacher || !scheduleData[selectedTeacher]) {
            containerDaily.innerHTML = '<p class="placeholder">Επιλέξτε καθηγητή από το μενού.</p>';
            dayLabel.textContent = daysStr[currentDayIndex];
            return;
        }

        const now = new Date();
        const isToday = now.getDay() === currentDayIndex;

        let labelText = daysStr[currentDayIndex];
        if (isToday) labelText += " (Σήμερα)";
        dayLabel.textContent = labelText;

        const todaysClasses = scheduleData[selectedTeacher][currentDayIndex] || [];
        const teacherDuties = (dutiesData[selectedTeacher] && dutiesData[selectedTeacher][String(currentDayIndex)]) || { before: [], breaks: {}, after: [] };

        containerDaily.innerHTML = '';

        if (timeSlots.length === 0) return;

        // 1. Εφημερίες πριν την έναρξη των μαθημάτων
        if (teacherDuties.before && teacherDuties.before.length > 0) {
            teacherDuties.before.forEach(d => {
                containerDaily.appendChild(createDutyElement(d.period, d.location));
            });
        }

        // 2. Διδακτικές ώρες και ενδιάμεσα διαλείμματα / εφημερίες
        timeSlots.forEach(slot => {
            if (slot.has_break_before) {
                const breakDuty = teacherDuties.breaks && teacherDuties.breaks[String(slot.id)];
                if (breakDuty) {
                    containerDaily.appendChild(createDutyElement(breakDuty.period, breakDuty.location));
                } else {
                    const breakEl = document.createElement('div');
                    breakEl.className = 'break-slot';
                    breakEl.innerHTML = `Διάλειμμα ${slot.break_start} - ${slot.break_end}`;
                    containerDaily.appendChild(breakEl);
                }
            }

            const classInfo = todaysClasses.find(c => c.hour === slot.id);
            const slotEl = document.createElement('div');

            let statusClass = '';
            if (isToday) {
                const [startH, startM] = slot.start.split(':').map(Number);
                const [endH, endM] = slot.end.split(':').map(Number);
                const startTime = new Date(now.getFullYear(), now.getMonth(), now.getDate(), startH, startM);
                const endTime = new Date(now.getFullYear(), now.getMonth(), now.getDate(), endH, endM);

                if (now > endTime) statusClass = 'past';
                else if (now >= startTime && now <= endTime) {
                    statusClass = 'current';
                }
            }

            if (classInfo) {
                slotEl.className = `slot ${statusClass}`;
                let tmima = classInfo.students || 'Κενό Τμήμα';
                let aithousa = (appConfig.showRooms && classInfo.room) ? ` <span class="room-text">| Αίθ. ${classInfo.room}</span>` : '';
                let mainTitle = tmima + aithousa;
                let subjHtml = (appConfig.showSubjects && classInfo.subject) ? `<div class="subject">${classInfo.subject}</div>` : '';

                slotEl.innerHTML = `
                    <div class="slot-time">${slot.id}η<span>${slot.start} - ${slot.end}</span></div>
                    <div class="slot-info">
                        <div class="main-title">${mainTitle}</div>
                        ${subjHtml}
                    </div>
                `;
            } else {
                slotEl.className = `slot empty ${statusClass}`;
                slotEl.innerHTML = `
                    <div class="slot-time">${slot.id}η<span>${slot.start} - ${slot.end}</span></div>
                    <div class="slot-info"><div class="main-title">Κενό</div></div>
                `;
            }
            containerDaily.appendChild(slotEl);
        });

        // 3. Εφημερίες μετά τη λήξη των μαθημάτων
        if (teacherDuties.after && teacherDuties.after.length > 0) {
            teacherDuties.after.forEach(d => {
                containerDaily.appendChild(createDutyElement(d.period, d.location));
            });
        }

        if (isToday) {
            const currentEl = document.querySelector('.slot.current');
            if (currentEl && !window.hasScrolled) {
                setTimeout(() => {
                    currentEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    window.hasScrolled = true;
                }, 500);
            }
        }
    }

    function renderWeeklySchedule() {
        const tableContainer = document.getElementById('weekly-table');
        tableContainer.innerHTML = '';

        if (!selectedTeacher || !scheduleData[selectedTeacher]) return;

        const teacherAllDuties = dutiesData[selectedTeacher] || {};

        let thead = '<thead><tr><th class="time-col">Ώρα</th>';
        weekDaysShort.forEach(day => {
            thead += `<th>${day}</th>`;
        });
        thead += '</tr></thead>';

        let tbody = '<tbody>';

        const hasBeforeAnyDay = [1, 2, 3, 4, 5].some(d => teacherAllDuties[String(d)] && teacherAllDuties[String(d)].before && teacherAllDuties[String(d)].before.length > 0);
        if (hasBeforeAnyDay) {
            let tr = '<tr><td class="duty-time-col">Εφημ.</td>';
            for (let d = 1; d <= 5; d++) {
                const list = (teacherAllDuties[String(d)] && teacherAllDuties[String(d)].before) || [];
                if (list.length > 0) {
                    tr += `<td class="w-duty-cell">${list.map(x => x.location).join(' / ')}</td>`;
                } else {
                    tr += '<td class="w-empty">-</td>';
                }
            }
            tr += '</tr>';
            tbody += tr;
        }

        timeSlots.forEach(slot => {
            if (slot.has_break_before) {
                const slotKey = String(slot.id);
                const hasBreakDutyAnyDay = [1, 2, 3, 4, 5].some(d => teacherAllDuties[String(d)] && teacherAllDuties[String(d)].breaks && teacherAllDuties[String(d)].breaks[slotKey]);
                if (hasBreakDutyAnyDay) {
                    let trDuty = '<tr><td class="duty-time-col">Εφημ.</td>';
                    for (let d = 1; d <= 5; d++) {
                        const bd = teacherAllDuties[String(d)] && teacherAllDuties[String(d)].breaks && teacherAllDuties[String(d)].breaks[slotKey];
                        if (bd) {
                            trDuty += `<td class="w-duty-cell">${bd.location}</td>`;
                        } else {
                            trDuty += '<td class="w-empty">-</td>';
                        }
                    }
                    trDuty += '</tr>';
                    tbody += trDuty;
                }
            }

            let tr = `<tr><td class="time-col">${slot.id}η</td>`;
            for (let d = 1; d <= 5; d++) {
                const classesForDay = scheduleData[selectedTeacher][d] || [];
                const cInfo = classesForDay.find(c => c.hour === slot.id);

                if (cInfo) {
                    let tmima = cInfo.students || '-';
                    let room = (appConfig.showRooms && cInfo.room) ? cInfo.room : '';
                    let subj = (appConfig.showSubjects && cInfo.subject) ? `<span class="w-subject">${cInfo.subject}</span>` : '';

                    let cellContent = `<span class="w-tmima">${tmima}</span>`;
                    if (room) cellContent += `<span class="w-room">${room}</span>`;
                    if (subj) cellContent += subj;

                    tr += `<td>${cellContent}</td>`;
                } else {
                    tr += `<td class="w-empty">-</td>`;
                }
            }
            tr += '</tr>';
            tbody += tr;
        });

        const hasAfterAnyDay = [1, 2, 3, 4, 5].some(d => teacherAllDuties[String(d)] && teacherAllDuties[String(d)].after && teacherAllDuties[String(d)].after.length > 0);
        if (hasAfterAnyDay) {
            let tr = '<tr><td class="duty-time-col">Εφημ.</td>';
            for (let d = 1; d <= 5; d++) {
                const list = (teacherAllDuties[String(d)] && teacherAllDuties[String(d)].after) || [];
                if (list.length > 0) {
                    tr += `<td class="w-duty-cell">${list.map(x => x.location).join(' / ')}</td>`;
                } else {
                    tr += '<td class="w-empty">-</td>';
                }
            }
            tr += '</tr>';
            tbody += tr;
        }

        tbody += '</tbody>';
        tableContainer.innerHTML = thead + tbody;
    }

    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('sw.js').catch(err => {
                swRegisterError = err.message;
                console.error('SW error:', err);
            });
        });
    }

    document.addEventListener('DOMContentLoaded', init);
    """
    with open(f"{folder_name}/app.js", "w", encoding="utf-8") as f:
        f.write(js_content)

    # 5. sw.js
    sw_content = r"""
    const CACHE_NAME = 'timetable-v__VERSION__';
    const urlsToCache = [
        './',
        './index.html',
        './style.css',
        './data.js',
        './app.js',
        './manifest.json',
        './icon.svg',
        './icon-192.png'
    ];

    self.addEventListener('install', event => {
        self.skipWaiting();
        event.waitUntil(
            caches.open(CACHE_NAME).then(cache => {
                return Promise.allSettled(
                    urlsToCache.map(url =>
                        fetch(url, { cache: 'no-store' })
                            .then(res => {
                                if (res.ok) return cache.put(url, res);
                            })
                            .catch(() => {})
                    )
                );
            })
        );
    });

    self.addEventListener('activate', event => {
        event.waitUntil(
            caches.keys().then(cacheNames => {
                return Promise.all(
                    cacheNames.map(cacheName => {
                        if (cacheName !== CACHE_NAME) {
                            return caches.delete(cacheName);
                        }
                    })
                );
            }).then(() => self.clients.claim())
        );
    });

    self.addEventListener('push', event => {
        let data = { title: 'Υπενθύμιση Μαθήματος', body: 'Ξεκινάει μάθημα σε 5 λεπτά.' };
        if (event.data) {
            try {
                data = event.data.json();
            } catch (e) {
                data.body = event.data.text();
            }
        }
        event.waitUntil(
            self.registration.showNotification(data.title, {
                body: data.body,
                icon: 'icon-192.png',
                badge: 'icon-192.png',
                vibrate: [200, 100, 200],
                tag: data.tag || 'school-push',
                renotify: true
            })
        );
    });

    self.addEventListener('notificationclick', event => {
        event.notification.close();
        event.waitUntil(
            clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clientList => {
                for (const client of clientList) {
                    if ('focus' in client) return client.focus();
                }
                if (clients.openWindow) return clients.openWindow('./');
            })
        );
    });

    self.addEventListener('fetch', event => {
        if (event.request.method !== 'GET') return;
        if (event.request.url.includes('.php')) return;

        if (event.request.url.includes('data.js')) {
            event.respondWith(
                fetch(event.request, { cache: 'no-store' }).then(response => {
                    const resClone = response.clone();
                    caches.open(CACHE_NAME).then(cache => cache.put('./data.js', resClone));
                    return response;
                }).catch(() => {
                    return caches.match('./data.js');
                })
            );
            return;
        }

        event.respondWith(
            fetch(event.request).then(response => {
                return caches.open(CACHE_NAME).then(cache => {
                    if (event.request.url.startsWith('http')) {
                        cache.put(event.request, response.clone());
                    }
                    return response;
                });
            }).catch(() => {
                return caches.match(event.request).then(cachedRes => {
                    if (cachedRes) return cachedRes;
                    if (event.request.mode === 'navigate') {
                        return caches.match('./index.html');
                    }
                    return null;
                });
            })
        );
    });
    """.replace("__VERSION__", str(version))

    with open(f"{folder_name}/sw.js", "w", encoding="utf-8") as f:
        f.write(sw_content)

    # 6. Αρχεία PHP (Web Push RFC 8291 & VAPID)
    if use_notifications:
        push_lib_php = r"""<?php
function base64url_encode($data) {
    return rtrim(strtr(base64_encode($data), '+/', '-_'), '=');
}

function base64url_decode($data) {
    $pad = strlen($data) % 4;
    if ($pad) {
        $data .= str_repeat('=', 4 - $pad);
    }
    return base64_decode(strtr($data, '-_', '+/'));
}

function get_vapid_keys() {
    $file = __DIR__ . '/vapid.json';
    if (file_exists($file)) {
        $data = json_decode(file_get_contents($file), true);
        if (!empty($data['privatePem']) && !empty($data['publicKey'])) {
            return $data;
        }
    }

    $res = openssl_pkey_new([
        'curve_name' => 'prime256v1',
        'private_key_type' => OPENSSL_KEYTYPE_EC,
    ]);
    if (!$res) {
        throw new Exception('OpenSSL EC P-256 key generation failed.');
    }

    openssl_pkey_export($res, $privatePem);
    $details = openssl_pkey_get_details($res);
    $x = str_pad($details['ec']['x'], 32, "\x00", STR_PAD_LEFT);
    $y = str_pad($details['ec']['y'], 32, "\x00", STR_PAD_LEFT);
    $rawPublic = "\x04" . $x . $y;

    $keys = [
        'privatePem' => $privatePem,
        'publicKey' => base64url_encode($rawPublic)
    ];
    file_put_contents($file, json_encode($keys, JSON_PRETTY_PRINT), LOCK_EX);
    return $keys;
}

function der_to_raw_signature($der) {
    $offset = 2;
    if (ord($der[1]) & 0x80) {
        $offset += (ord($der[1]) & 0x7f);
    }
    $rLen = ord($der[$offset + 1]);
    $r = substr($der, $offset + 2, $rLen);
    $r = str_pad(ltrim($r, "\x00"), 32, "\x00", STR_PAD_LEFT);

    $offset += 2 + $rLen;
    $sLen = ord($der[$offset + 1]);
    $s = substr($der, $offset + 2, $sLen);
    $s = str_pad(ltrim($s, "\x00"), 32, "\x00", STR_PAD_LEFT);

    return $r . $s;
}

function raw_public_to_pem($raw65) {
    $derHeader = hex2bin('3059301306072a8648ce3d020106082a8648ce3d030107034200');
    $der = $derHeader . $raw65;
    return "-----BEGIN PUBLIC KEY-----\n" . chunk_split(base64_encode($der), 64, "\n") . "-----END PUBLIC KEY-----\n";
}

function hkdf_sha256($salt, $ikm, $info, $length) {
    $prk = hash_hmac('sha256', $ikm, $salt, true);
    $t = '';
    $lastBlock = '';
    for ($i = 1; strlen($t) < $length; $i++) {
        $lastBlock = hash_hmac('sha256', $lastBlock . $info . chr($i), $prk, true);
        $t .= $lastBlock;
    }
    return substr($t, 0, $length);
}

function send_web_push($subscription, $payloadArray, $vapidKeys) {
    if (empty($subscription['endpoint']) || empty($subscription['keys']['p256dh']) || empty($subscription['keys']['auth'])) {
        return ['code' => 400, 'error' => 'Invalid subscription object'];
    }

    $endpoint = $subscription['endpoint'];
    $uaPublicRaw = base64url_decode($subscription['keys']['p256dh']);
    $authSecret = base64url_decode($subscription['keys']['auth']);

    $localKey = openssl_pkey_new([
        'curve_name' => 'prime256v1',
        'private_key_type' => OPENSSL_KEYTYPE_EC,
    ]);
    $localDetails = openssl_pkey_get_details($localKey);
    $asPublicRaw = "\x04"
        . str_pad($localDetails['ec']['x'], 32, "\x00", STR_PAD_LEFT)
        . str_pad($localDetails['ec']['y'], 32, "\x00", STR_PAD_LEFT);

    $peerPubPem = raw_public_to_pem($uaPublicRaw);
    $peerPubKey = openssl_pkey_get_public($peerPubPem);
    $sharedSecret = openssl_pkey_derive($peerPubKey, $localKey, 32);
    if ($sharedSecret === false) {
        return ['code' => 500, 'error' => 'ECDH derive failed'];
    }

    $salt = random_bytes(16);
    $keyInfo = "WebPush: info\x00" . $uaPublicRaw . $asPublicRaw;
    $ikm = hkdf_sha256($authSecret, $sharedSecret, $keyInfo, 32);

    $cek = hkdf_sha256($salt, $ikm, "Content-Encoding: aes128gcm\x00", 16);
    $nonce = hkdf_sha256($salt, $ikm, "Content-Encoding: nonce\x00", 12);

    $plaintext = json_encode($payloadArray, JSON_UNESCAPED_UNICODE) . "\x02";
    $tag = '';
    $ciphertext = openssl_encrypt($plaintext, 'aes-128-gcm', $cek, OPENSSL_RAW_DATA, $nonce, $tag, '', 16);

    $body = $salt . pack('N', 4096) . chr(strlen($asPublicRaw)) . $asPublicRaw . $ciphertext . $tag;

    $parts = parse_url($endpoint);
    $aud = $parts['scheme'] . '://' . $parts['host'] . (isset($parts['port']) ? ':' . $parts['port'] : '');

    $jwtHeader = base64url_encode(json_encode(['typ' => 'JWT', 'alg' => 'ES256']));
    $jwtPayload = base64url_encode(json_encode([
        'aud' => $aud,
        'exp' => time() + 43200,
        'sub' => 'mailto:admin@school.gr'
    ]));

    $unsignedToken = $jwtHeader . '.' . $jwtPayload;
    $privKey = openssl_pkey_get_private($vapidKeys['privatePem']);
    openssl_sign($unsignedToken, $derSig, $privKey, OPENSSL_ALGO_SHA256);
    $rawSig = der_to_raw_signature($derSig);
    $jwt = $unsignedToken . '.' . base64url_encode($rawSig);

    $ch = curl_init($endpoint);
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => $body,
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 15,
        CURLOPT_HTTPHEADER => [
            'Content-Type: application/octet-stream',
            'Content-Encoding: aes128gcm',
            'TTL: 300',
            'Urgency: high',
            'Authorization: vapid t=' . $jwt . ', k=' . $vapidKeys['publicKey']
        ]
    ]);

    $response = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlErr = curl_error($ch);
    curl_close($ch);

    return ['code' => $httpCode, 'response' => $response, 'error' => $curlErr];
}
"""
        with open(f"{folder_name}/push_lib.php", "w", encoding="utf-8") as f:
            f.write(push_lib_php)

        subscribe_php = r"""<?php
header('Content-Type: application/json; charset=utf-8');
require_once __DIR__ . '/push_lib.php';

try {
    $vapid = get_vapid_keys();
} catch (Exception $e) {
    http_response_code(500);
    echo json_encode(['error' => $e->getMessage()]);
    exit;
}

if ($_SERVER['REQUEST_METHOD'] === 'GET' && ($_GET['action'] ?? '') === 'vapid') {
    echo json_encode(['publicKey' => $vapid['publicKey']]);
    exit;
}

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $input = json_decode(file_get_contents('php://input'), true);
    if (!$input) {
        http_response_code(400);
        echo json_encode(['error' => 'Invalid JSON']);
        exit;
    }

    $subsFile = __DIR__ . '/subscriptions.json';
    $subs = file_exists($subsFile) ? json_decode(file_get_contents($subsFile), true) : [];
    if (!is_array($subs)) $subs = [];

    $action = $input['action'] ?? '';

    if ($action === 'subscribe' && !empty($input['teacher']) && !empty($input['subscription']['endpoint'])) {
        $endpoint = $input['subscription']['endpoint'];
        $subs[$endpoint] = [
            'teacher' => $input['teacher'],
            'subscription' => $input['subscription'],
            'updated_at' => date('Y-m-d H:i:s')
        ];
        file_put_contents($subsFile, json_encode($subs, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), LOCK_EX);
        echo json_encode(['status' => 'ok']);
        exit;
    }

    if ($action === 'unsubscribe' && !empty($input['endpoint'])) {
        $endpoint = $input['endpoint'];
        if (isset($subs[$endpoint])) {
            unset($subs[$endpoint]);
            file_put_contents($subsFile, json_encode($subs, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), LOCK_EX);
        }
        echo json_encode(['status' => 'ok']);
        exit;
    }
}

http_response_code(400);
echo json_encode(['error' => 'Bad request']);
"""
        with open(f"{folder_name}/subscribe.php", "w", encoding="utf-8") as f:
            f.write(subscribe_php)

        cron_push_php = r"""<?php
date_default_timezone_set('Europe/Athens');

$expectedKey = '__CRON_KEY__';
$providedKey = $_GET['key'] ?? '';
if (!hash_equals($expectedKey, $providedKey)) {
    http_response_code(403);
    exit("Forbidden: Invalid key.\n");
}

require_once __DIR__ . '/push_lib.php';

$subsFile = __DIR__ . '/subscriptions.json';
$dataFile = __DIR__ . '/data.json';
$logFile  = __DIR__ . '/sent_log.json';

if (!file_exists($subsFile) || !file_exists($dataFile)) {
    exit("No subscriptions or data.\n");
}

$subs = json_decode(file_get_contents($subsFile), true);
$data = json_decode(file_get_contents($dataFile), true);
if (empty($subs) || empty($data['timeSlots']) || empty($data['scheduleData'])) {
    exit("Empty data.\n");
}

$vapid = get_vapid_keys();
$showRooms = $data['config']['showRooms'] ?? true;
$showSubjects = $data['config']['showSubjects'] ?? true;

if (isset($_GET['test']) && $_GET['test'] == '1') {
    header('Content-Type: application/json; charset=utf-8');
    $results = [];
    foreach ($subs as $endpoint => $entry) {
        $res = send_web_push($entry['subscription'], [
            'title' => 'Δοκιμή Web Push!',
            'body'  => 'Επιτυχής σύνδεση για: ' . $entry['teacher'],
            'tag'   => 'test-push-' . time()
        ], $vapid);
        $results[] = ['teacher' => $entry['teacher'], 'http_code' => $res['code'], 'error' => $res['error']];
    }
    echo json_encode(['status' => 'tested', 'time' => date('H:i:s'), 'results' => $results], JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
    exit;
}

$dayOfWeek = (int)date('N');
if ($dayOfWeek < 1 || $dayOfWeek > 5) {
    exit("Weekend.\n");
}

$todayStr = date('Y-m-d');
$now = time();
$sentLog = file_exists($logFile) ? json_decode(file_get_contents($logFile), true) : [];
if (!is_array($sentLog)) $sentLog = [];

foreach ($sentLog as $key => $val) {
    if (strpos($key, $todayStr) !== 0) {
        unset($sentLog[$key]);
    }
}

$subsChanged = false;
$logChanged = false;

foreach ($data['timeSlots'] as $slot) {
    $hourId = $slot['id'];
    $slotStartTs = strtotime($todayStr . ' ' . $slot['start'] . ':00');
    $diffSeconds = $slotStartTs - $now;

    if ($diffSeconds >= 240 && $diffSeconds <= 330) {
        $logKey = $todayStr . '_hour_' . $hourId;
        if (isset($sentLog[$logKey])) {
            continue;
        }

        foreach ($subs as $endpoint => $entry) {
            $teacher = $entry['teacher'];
            $classes = $data['scheduleData'][$teacher][(string)$dayOfWeek] ?? [];

            foreach ($classes as $c) {
                if ((int)$c['hour'] === (int)$hourId) {
                    $tmima = $c['students'] ?: '-';
                    $roomPart = ($showRooms && !empty($c['room'])) ? ' | Αίθ. ' . $c['room'] : '';
                    $subjPart = ($showSubjects && !empty($c['subject'])) ? ' (' . $c['subject'] . ')' : '';

                    $payload = [
                        'title' => "Μάθημα σε 5' ({$slot['start']}): {$tmima}",
                        'body'  => "Τμήμα: {$tmima}{$roomPart}{$subjPart}",
                        'tag'   => $logKey
                    ];

                    $res = send_web_push($entry['subscription'], $payload, $vapid);
                    if ($res['code'] === 404 || $res['code'] === 410) {
                        unset($subs[$endpoint]);
                        $subsChanged = true;
                    }
                }
            }
        }

        $sentLog[$logKey] = date('H:i:s');
        $logChanged = true;
    }
}

if ($subsChanged) {
    file_put_contents($subsFile, json_encode($subs, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), LOCK_EX);
}
if ($logChanged) {
    file_put_contents($logFile, json_encode($sentLog, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), LOCK_EX);
}
echo "Checked at " . date('H:i:s') . "\n";
""".replace("__CRON_KEY__", cron_key)

        with open(f"{folder_name}/cron_push.php", "w", encoding="utf-8") as f:
            f.write(cron_push_php)

    # 7. .htaccess
    htaccess_content = r"""RewriteEngine On
RewriteCond %{HTTPS} !=on
RewriteCond %{HTTP:X-Forwarded-Proto} !https [NC]
RewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [L,R=301]

<FilesMatch "^(vapid|subscriptions|sent_log)\.json$">
    Require all denied
</FilesMatch>
"""
    with open(f"{folder_name}/.htaccess", "w", encoding="utf-8") as f:
        f.write(htaccess_content)

    # 8. manifest.json & εικονίδια
    manifest_content = r"""{
      "name": "Πρόγραμμα Σχολείου",
      "short_name": "Πρόγραμμα",
      "start_url": "./",
      "display": "standalone",
      "background_color": "#f4f7f6",
      "theme_color": "#1976d2",
      "icons": [
        {
          "src": "icon.svg",
          "sizes": "192x192",
          "type": "image/svg+xml",
          "purpose": "any maskable"
        },
        {
          "src": "icon.svg",
          "sizes": "512x512",
          "type": "image/svg+xml",
          "purpose": "any maskable"
        },
        {
          "src": "icon-192.png",
          "sizes": "192x192",
          "type": "image/png"
        }
      ]
    }"""
    with open(f"{folder_name}/manifest.json", "w", encoding="utf-8") as f:
        f.write(manifest_content)

    svg_icon = r"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
        <rect width="512" height="512" fill="#1976d2" rx="100"/>
        <text x="50%" y="50%" dominant-baseline="central" text-anchor="middle" font-size="260">📅</text>
    </svg>"""
    with open(f"{folder_name}/icon.svg", "w", encoding="utf-8") as f:
        f.write(svg_icon)

    icon_b64 = "iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAMAAABlApw1AAAABGdBTUEAALGPC/xhBQAAAAFzUkdCAK7OHOkAAAAzUExURQAAABl20hl20hl20hl20hl20hl20hl20hl20hl20hl20hl20hl20hl20hl20hl20hl20g1kYugAAAAQdFJOUwAHS1G2YwAAAOtJREFUeNrt20EKwkAQheFJh0ncyKzX+9+rKxEUQhD0C/wPhbI+1NBUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPjP8ehmO7m6eTqP8+F4uvn0cQv0A6e9L3aJ2zPQu1Z2b+zG0E52H2xn83q1+wYAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAODjBx8kZ5Q32XvjNpbR2A2v+zI2drcb2N0e/X1x3v516R0AAAAAAAAAAAAAAAAAAAAAAAAAAAAAALjCDzHAAQ+3kYFfAAAAAElFTkSuQmCC"
    with open(f"{folder_name}/icon-192.png", "wb") as f:
        f.write(base64.b64decode(icon_b64))

    print(f"\nΕΠΙΤΥΧΙΑ! Ο φάκελος '{folder_name}' δημιουργήθηκε.")
    if use_notifications:
        print("\n" + "="*60)
        print("URL ΓΙΑ ΤΟ CRON-JOB.ORG:")
        print(f"https://lyk-mous-dramas.dra.sch.gr/timetable_app/cron_push.php?key={cron_key}")
        print("\nURL ΓΙΑ ΑΜΕΣΗ ΔΟΚΙΜΗ ΑΠΟ ΤΟΝ BROWSER:")
        print(f"https://lyk-mous-dramas.dra.sch.gr/timetable_app/cron_push.php?key={cron_key}&test=1")
        print("="*60)

if __name__ == "__main__":
    fet_file = input("Δώσε το όνομα/path του .fet αρχείου (π.χ. 1.fet): ")
    xml_file = input("Δώσε το όνομα/path του .xml αρχείου (π.χ. 1.xml): ")

    use_duties_input = input("Θέλεις να προσθέσεις αρχείο με εφημερίες; (Ν/ο) [Enter για Ναι]: ").strip().lower()
    include_duties = use_duties_input not in ['o', 'ο', 'οχι', 'όχι', 'no', 'n']
    duties_file = None
    if include_duties:
        duties_file = input("Δώσε το όνομα/path του αρχείου εφημεριών .xml (π.χ. efimeries.xml): ").strip()

    use_notif = input("Θέλεις να υπάρχει σύστημα ειδοποιήσεων στην εφαρμογή; (Ν/ο) [Enter για Ναι]: ").strip().lower()
    enable_notifications = use_notif not in ['o', 'ο', 'οχι', 'όχι', 'no', 'n']

    use_rooms = input("Να εμφανίζει τις αίθουσες; (Ν/ο) [Enter για Ναι]: ").strip().lower()
    show_rooms = use_rooms not in ['o', 'ο', 'οχι', 'όχι', 'no', 'n']

    use_subjects = input("Να εμφανίζει τα μαθήματα/αντικείμενα; (Ν/ο) [Enter για Ναι]: ").strip().lower()
    show_subjects = use_subjects not in ['o', 'ο', 'οχι', 'όχι', 'no', 'n']

    if not os.path.exists(fet_file) or not os.path.exists(xml_file):
        print("Ένα ή και τα δύο βασικά αρχεία (.fet / .xml) δεν βρέθηκαν! Βεβαιώσου ότι είναι στον ίδιο φάκελο με το script.")
    elif include_duties and (not duties_file or not os.path.exists(duties_file)):
        print("Το αρχείο εφημεριών δεν βρέθηκε! Έλεγξε το όνομα ή το path του αρχείου.")
    else:
        try:
            schedule_data, hours_count, days_map = parse_both_files(fet_file, xml_file)
            time_slots = get_real_times(hours_count)
            duties_data = {}
            if include_duties and duties_file:
                duties_data = parse_duties_file(duties_file, time_slots, schedule_data, days_map)
            create_pwa_folder(schedule_data, time_slots, duties_data, enable_notifications, show_rooms, show_subjects)
        except Exception as e:
            print(f"Σφάλμα κατά την επεξεργασία: {e}")
