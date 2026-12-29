import argparse, asyncio, os, re
from telethon import TelegramClient, events

BOT = "AniBattleCardsBot"
MAX_RESTARTS = 15

def log(msg):
    print(msg, flush=True)

async def last_msg(c):
    return (await c.get_messages(BOT, limit=1))[0]

async def wait_update(c, prev_id, prev_txt, timeout=0.8):
    loop = asyncio.get_running_loop()
    fut = loop.create_future()

    async def handler(ev):
        m = ev.message
        if m.id != prev_id or (m.text or "") != prev_txt:
            if not fut.done():
                fut.set_result(m)

    c.add_event_handler(handler, events.NewMessage(chats=BOT))
    c.add_event_handler(handler, events.MessageEdited(chats=BOT))
    try:
        return await asyncio.wait_for(fut, timeout=timeout)
    except asyncio.TimeoutError:
        return await last_msg(c)
    finally:
        c.remove_event_handler(handler, events.NewMessage)
        c.remove_event_handler(handler, events.MessageEdited)

def find_btn(m, part):
    p = part.lower()
    for row in (m.buttons or []):
        for b in row:
            if p in (b.text or "").lower():
                return b
    return None

def find_tower_storm_btn(m):
    patterns = (
        r"штурм\s*\d+\s*этаж",
        r"штурм.*этаж",
        r"штурм",
    )
    for pat in patterns:
        rx = re.compile(pat, re.I)
        for row in (m.buttons or []):
            for b in row:
                if rx.search(b.text or ""):
                    return b
    return None

def parse_energy_pair(msg):
    txt = msg.text or ""
    have = None
    m_have = re.search(r"\(\s*у\s*вас\s*(\d+)\s*\)", txt, re.I)
    if m_have:
        have = int(m_have.group(1))
    else:
        m_en = re.search(r"Энергия:\s*(\d+)\s*/\s*\d+", txt, re.I)
        if m_en:
            have = int(m_en.group(1))

    cost = None
    m_cost = re.search(r"Стоимость:\s*(\d+)\s*энерг", txt, re.I)
    if m_cost:
        cost = int(m_cost.group(1))
    else:
        fight = find_btn(msg, "В бой")
        if fight:
            m_btn = re.search(r"(\d+)", fight.text or "")
            if m_btn:
                cost = int(m_btn.group(1))
    return have, cost

def has_no_energy(msg):
    txt = msg.text or ""
    have, cost = parse_energy_pair(msg)
    if have is not None:
        need = cost if cost is not None else 5
        if have < need:
            return True
    t = txt.lower()
    return any(k in t for k in (
        "не хватает энерг",
        "недостаточно энерг",
        "нет энерг",
        "закончилась энерг",
        "мало энерг",
        "энергия: 0/",
        "у вас 0",
        "0 энергии",
    ))

def is_restart_notice(msg):
    txt = msg.text or ""
    t = txt.lower()
    has_buttons = bool(msg.buttons)

    if not has_buttons and re.search(r"уровень аккаунта\s*\d+", t):
        return True
    if not has_buttons and ("повышение уровня" in t or "новый уровень" in t):
        return True
    if "новая карта готова" in t:
        return True
    for row in (msg.buttons or []):
        for b in row:
            bt = (b.text or "").strip().lower()
            if bt == "получить карту":
                return True
    return False

def msg_sig(m):
    ed = getattr(m, "edit_date", None)
    return (m.id, m.text or "", ed.timestamp() if ed else 0.0)

async def click_btn_fast(c, b, pause=0.25):
    log(f"click: {b.text}")
    try:
        await b.click()
    except Exception as e:
        log(f"retry: {e}")
        await asyncio.sleep(0.15)
        try:
            await b.click()
        except Exception:
            return False
    if pause:
        await asyncio.sleep(pause)
    return True

async def click_btn(c, b, pause=0.1, wait=0.6, msg=None):
    prev_id = msg.id if msg else 0
    prev_txt = (msg.text or "") if msg else ""
    ok = await click_btn_fast(c, b, pause=0.0)
    if not ok:
        return None
    res = await wait_update(c, prev_id, prev_txt, timeout=wait) if wait else None
    if pause:
        await asyncio.sleep(pause)
    return res

async def click_part(c, part, pause=0.1, wait=0.5):
    m = await last_msg(c)
    b = find_btn(m, part)
    if not b:
        return False
    await click_btn(c, b, pause=pause, wait=wait, msg=m)
    return True

async def send_menu(c, text, pause=0.15, wait=0.5):
    m = await last_msg(c)
    log(f"send: {text}")
    await c.send_message(BOT, text)
    await wait_update(c, m.id, m.text or "", timeout=wait)
    if pause:
        await asyncio.sleep(pause)

async def open_battle_menu(c):
    for _ in range(3):
        await send_menu(c, "Бой", pause=0.15, wait=0.5)
        m = await last_msg(c)
        if any(find_btn(m, k) for k in ("Башня", "Кампания", "Крафт")):
            return True
        for back in ("К главе", "Назад", "Боевой центр"):
            if await click_part(c, back, pause=0.1, wait=0.5):
                break
        await asyncio.sleep(0.15)
    return False

def tower_attempts_left(txt):
    if "попытки кончились" in (txt or "").lower():
        return 0
    m = re.search(r"Попыток:\s*(\d+)\s*/\s*\d+", txt or "", re.I)
    return int(m.group(1)) if m else None

async def tower_grind_loop(c, label):
    idle = 0
    last_sig = None
    same_sig_count = 0

    while idle < 5:
        m = await last_msg(c)
        txt = m.text or ""
        left = tower_attempts_left(txt)
        if left == 0:
            log(f"{label}: 0 attempts")
            return False

        rep = (
            find_btn(m, "Повторный подъём")
            or find_btn(m, "Повторный подъем")
            or find_btn(m, "повторн")
        )
        if rep:
            idle = 0
            sig = msg_sig(m)
            same_sig_count = same_sig_count + 1 if sig == last_sig else 1
            last_sig = sig
            if same_sig_count >= 4:
                storm = find_tower_storm_btn(m)
                if storm:
                    log(f"{label}: repeat stuck -> {storm.text}")
                    await click_btn(c, storm, pause=0.2, wait=0.8, msg=m)
                    same_sig_count = 0
                    continue
            await click_btn(c, rep, pause=0.2, wait=0.8, msg=m)
            continue

        storm = find_tower_storm_btn(m)
        if storm:
            idle = 0
            same_sig_count = 0
            log(f"{label}: no repeat -> {storm.text}")
            await click_btn(c, storm, pause=0.2, wait=0.8, msg=m)
            continue

        idle += 1
        await asyncio.sleep(0.4)
    return True

async def farm_tower(c):
    if not await open_battle_menu(c):
        log("tower: no battle menu")
        return
    if not await click_part(c, "Башня Испытаний", pause=0.15, wait=0.6):
        return
    await click_part(c, "дань", pause=0.15, wait=0.6)
    await tower_grind_loop(c, "tower")
    log("tower -> campaign")

async def wait_battle_end(c, retry_token, timeout=0.5):
    deadline = asyncio.get_running_loop().time() + timeout
    m = await last_msg(c)
    while asyncio.get_running_loop().time() < deadline:
        if find_btn(m, retry_token) or find_btn(m, "В бой") or find_btn(m, "Авто-бой") or has_no_energy(m):
            return m
        await asyncio.sleep(0.15)
        m = await last_msg(c)
    return m

def get_campaign_target(session_name):
    name = os.path.basename(session_name).lower().replace(".session", "")
    if name in ("acc1", "pc_acc1"):
        return "12.", "12-5", name
    return "11.", "11-3", name

async def farm_campaign(c, session_name):
    chapter, stage, name = get_campaign_target(session_name)
    log(f"campaign: {name} -> {stage}")
    if not await open_battle_menu(c):
        log("campaign: no battle menu")
        return
    if not await click_part(c, "Кампания", pause=0.15, wait=0.5):
        return
    if not await click_part(c, chapter, pause=0.15, wait=0.5):
        return
    if not await click_part(c, stage, pause=0.15, wait=0.5):
        return

    m0 = await last_msg(c)
    have, cost = parse_energy_pair(m0)
    if have is not None and cost is not None:
        log(f"campaign: energy {have}/{cost}")
        if have < cost:
            log("campaign: energy < cost -> craft")
            return
    elif has_no_energy(m0):
        log("campaign: no energy -> craft")
        return

    if not await click_part(c, "В бой", pause=0.1, wait=0.5):
        return

    empty_streak = 0
    retry_no_change = 0
    last_retry_sig = None
    while True:
        m = await last_msg(c)
        have, cost = parse_energy_pair(m)
        if have is not None and cost is not None and have < cost:
            log(f"campaign: energy {have}/{cost} -> craft")
            break
        if has_no_energy(m):
            log("campaign: no energy")
            break

        retry = find_btn(m, "Ещё раз") or find_btn(m, "еще раз")
        if retry:
            empty_streak = 0
            sig = msg_sig(m)
            if sig == last_retry_sig:
                retry_no_change += 1
                log(f"campaign: retry no response ({retry_no_change}/5)")
                if retry_no_change >= 5:
                    log("campaign: retry no response x5 -> craft")
                    break
            else:
                retry_no_change = 1
                last_retry_sig = sig
            await click_btn_fast(c, retry, pause=0.25)
            continue

        auto = find_btn(m, "Авто-бой") or find_btn(m, "авто")
        if auto:
            empty_streak = 0
            last_retry_sig = None
            retry_no_change = 0
            await click_btn_fast(c, auto, pause=0.0)
            m2 = await wait_battle_end(c, "раз", timeout=0.5)
            if has_no_energy(m2):
                log("campaign: no energy after battle")
                break
            continue

        fight = find_btn(m, "В бой")
        if fight:
            empty_streak = 0
            last_retry_sig = None
            retry_no_change = 0
            await click_btn(c, fight, pause=0.1, wait=0.5, msg=m)
            continue

        empty_streak += 1
        if empty_streak >= 4:
            log("campaign: stuck -> craft")
            break
        await asyncio.sleep(0.25)

async def farm_craft(c):
    log("campaign -> craft")
    if not await open_battle_menu(c):
        log("craft: no battle menu")
        return
    if not await click_part(c, "Крафт", pause=0.15, wait=0.5):
        log("craft: no Craft button")
        return
    if not await click_part(c, "Запретные земли", pause=0.15, wait=0.5):
        log("craft: no Forbidden Lands button")
        return
    m = await last_msg(c)
    if re.search(r"Энергия:\s*0\s*/\s*\d+", m.text or ""):
        log("craft: 0 energy, skip")
        return
    if not await click_part(c, "Бездна", pause=0.15, wait=0.5):
        log("craft: no Abyss button")
        return

    empty_streak = 0
    retry_no_change = 0
    last_retry_sig = None
    while True:
        m = await last_msg(c)
        if has_no_energy(m) or re.search(r"Энергия:\s*0\s*/\s*\d+", m.text or ""):
            log("craft: no energy")
            break

        retry = find_btn(m, "Ещё вылазка") or find_btn(m, "вылазк")
        if retry:
            empty_streak = 0
            sig = msg_sig(m)
            if sig == last_retry_sig:
                retry_no_change += 1
                log(f"craft: retry no response ({retry_no_change}/5)")
                if retry_no_change >= 5:
                    log("craft: retry no response x5 -> stop")
                    break
            else:
                retry_no_change = 1
                last_retry_sig = sig
            await click_btn_fast(c, retry, pause=0.25)
            continue

        auto = find_btn(m, "Авто-бой") or find_btn(m, "авто")
        if auto:
            empty_streak = 0
            last_retry_sig = None
            retry_no_change = 0
            await click_btn_fast(c, auto, pause=0.0)
            m2 = await wait_battle_end(c, "вылазк", timeout=0.5)
            if has_no_energy(m2):
                log("craft: no energy after battle")
                break
            continue

        abyss = find_btn(m, "Бездна")
        if abyss:
            empty_streak = 0
            last_retry_sig = None
            retry_no_change = 0
            await click_btn(c, abyss, pause=0.1, wait=0.5, msg=m)
            continue

        empty_streak += 1
        if empty_streak >= 4:
            log("craft: stuck, stop")
            break
        await asyncio.sleep(0.25)

async def run_all(c, session_name):
    seen_restarts = set()
    for _ in range(MAX_RESTARTS):
        loop = asyncio.get_running_loop()
        restart_fut = loop.create_future()

        async def on_notice_msg(ev):
            msg = ev.message
            if getattr(ev, "out", False):
                return
            if not is_restart_notice(msg):
                return
            if msg.id not in seen_restarts and not restart_fut.done():
                snippet = (msg.text or "").replace("\n", " ")[:60]
                restart_fut.set_result((msg.id, snippet))

        c.add_event_handler(on_notice_msg, events.NewMessage(chats=BOT))

        async def cycle():
            await farm_tower(c)
            await farm_campaign(c, session_name)
            await farm_craft(c)
            return "done"

        async def _wait_restart():
            return await restart_fut

        task = asyncio.create_task(cycle())
        watcher = asyncio.create_task(_wait_restart())
        try:
            done, pending = await asyncio.wait(
                {task, watcher}, return_when=asyncio.FIRST_COMPLETED
            )
            for p in pending:
                p.cancel()
                try:
                    await p
                except asyncio.CancelledError:
                    pass
            if watcher in done and not watcher.cancelled():
                mid, snippet = watcher.result()
                seen_restarts.add(mid)
                log(f"notice {mid} ({snippet}) -> restart cycle")
                continue
            task.result()
            break
        finally:
            c.remove_event_handler(on_notice_msg, events.NewMessage)
    log("farm done")

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--api-id", type=int, required=True)
    ap.add_argument("--api-hash", required=True)
    ap.add_argument("--mode", choices=["daily", "every5h"], required=True)
    a = ap.parse_args()
    c = TelegramClient(a.session, a.api_id, a.api_hash)
    await c.start()
    await run_all(c, a.session)
    await c.disconnect()

asyncio.run(main())
