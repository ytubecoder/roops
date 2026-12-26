#!/usr/bin/env python3
"""infra-updates digest: grade every pending item against the hold policy.

Reads the raw inputs the precheck gathered and prints the digest the engine reports from.
Every verdict is final: an item with no upstream release date is aged from the day that
exact version was first seen here (first-seen.json), never from an older version's date.
"""
import argparse, json, os, re, sys, datetime as dt

ap = argparse.ArgumentParser()
ap.add_argument("inputs")
ap.add_argument("--hold-days", type=int, default=7)
ap.add_argument("--first-seen", default="")
ap.add_argument("--first-seen-out", default="")
ap.add_argument("--now", default="", help="ISO time, for tests")
args = ap.parse_args()
inputs, HOLD, STALE, KEVW, AUTOUPD_MAX = args.inputs, args.hold_days, 3, 30, 3
SEEN_KEEP_DAYS = 120
now = dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now(dt.timezone.utc)
today = now.date()

def read(name):
    p = os.path.join(inputs, name)
    return open(p, errors="replace").read() if os.path.exists(p) else ""

def jload(name, default):
    try:
        return json.load(open(os.path.join(inputs, name)))
    except Exception:
        return default

def load_seen(path):
    try:
        data = json.load(open(path))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

SEEN = load_seen(args.first_seen)

def first_seen(host, comp, version):
    """The day this exact candidate version first appeared; today when it is new."""
    entry = SEEN.setdefault(f"{host}|{comp}|{version}", {"first": today.isoformat()})
    entry["last"] = today.isoformat()
    return entry["first"]

def grade(day):
    """-> (verdict, age in days) for a release or first-seen date."""
    age = (today - dt.date.fromisoformat(day)).days
    return ("ready" if age >= HOLD else f"wait({HOLD - age}d)"), age

# --- upstream release tables: repo -> {normalised version: published date}, plus latest
def gh_table(repo):
    rel = jload(f"gh-{repo}.json", [])
    if not isinstance(rel, list): rel = []
    table, latest = {}, None
    for r in rel:
        if r.get("draft"): continue
        tag = (r.get("tag_name") or "").lstrip("v")
        pub = (r.get("published_at") or "")[:10]
        table[tag] = pub
        if latest is None and not r.get("prerelease"):
            latest = (tag, pub)
    return table, latest

GH = {k: gh_table(k) for k in ["moby", "compose", "buildx", "containerd", "tailscale", "caddy", "immich",
                               "core", "operating-system", "supervisor", "open-webui", "postiz-app", "uptime-kuma"]}
# apt package name -> upstream repo key, where the repo URL alone is ambiguous (Docker's repo ships four projects)
PKG_UPSTREAM = {"docker-compose-plugin": "compose", "docker-buildx-plugin": "buildx", "containerd.io": "containerd",
                "docker-ce": "moby", "docker-ce-cli": "moby", "docker-ce-rootless-extras": "moby"}

plex = jload("plex.json", {})
plex_latest = None
try:
    lin = plex["computer"]["Linux"]
    plex_latest = (lin["version"], dt.datetime.fromtimestamp(int(lin["release_date"]), dt.timezone.utc).date().isoformat())
except Exception:
    pass

# --- classify an apt candidate by its repo URL
def classify(url):
    u = url or ""
    if "security.debian.org" in u or "-security" in u: return "debian-security", None
    if "deb.debian.org" in u or "debian.org" in u: return "debian", None
    if "download.docker.com" in u: return "third-party", "moby"
    if "pkgs.tailscale.com" in u: return "third-party", "tailscale"
    if "cloudsmith.io/public/caddy" in u or "caddy" in u: return "third-party", "caddy"
    if "downloads.plex.tv" in u or "repo.plex.tv" in u: return "third-party", "plex"
    if "proxmox.com" in u: return "third-party", "proxmox"
    if u in ("?", ""): return "unknown-origin", None
    return "third-party", None

def short_ver(v):
    # 5:29.9.3-1~debian.13~trixie -> 29.9.3 ; 1.43.5.11079-b3b13e506 -> 1.43.5.11079-b3b13e506 ; 1.104.5 -> 1.104.5
    v = v.split(":", 1)[-1]
    v = re.split(r"[-~+]", v)[0] if not v.startswith("1.43") else v
    return v

def verdict_for(cls, src, ver):
    """-> (verdict, released, age) ; verdict in apply-now | ready | wait | unknown-age"""
    if cls in ("debian-security", "debian"):
        return "apply-now", None, None
    released = None
    if src == "plex" and plex_latest and ver.startswith(plex_latest[0]):
        released = plex_latest[1]
    elif src in GH:
        released = GH[src][0].get(short_ver(ver))
    if released is None:
        return "unknown-age", None, None
    verdict, age = grade(released)
    return verdict, released, age

pending, reboot, unreachable, stale, notes, stalled = [], [], [], [], [], []
undated = 0  # items aged from first sight because upstream gives no date

def add(host, comp, inst, cand, cls, verdict, released=None, age=None):
    global undated
    if verdict == "unknown-age":
        undated += 1
        day = first_seen(host, comp, cand)
        verdict, age = grade(day)
        released = f"seen {day}"
    pending.append(dict(host=host, comp=comp, inst=inst, cand=cand, cls=cls, verdict=verdict,
                        released=released or "-", age="-" if age is None else age))

# --- Debian hosts
for host in ["pve1", "firstparty", "thirdparty", "ntp", "media", "evilempire", "rustcombat"]:
    txt = read(f"{host}.txt")
    if "UNREACHABLE" in txt or not txt.strip():
        unreachable.append(f"{host}: {txt.strip()[:160] or 'no output'}")
        continue
    for line in txt.splitlines():
        if line.startswith("LISTAGE "):
            a = line.split()[1]
            if a == "unknown" or int(a) > STALE: stale.append(f"{host}: apt lists {a} days old")
        elif line.startswith("KERNEL "):
            parts = line.split()
            run = parts[1] if len(parts) > 1 else "?"
            newest = parts[2] if len(parts) > 2 else ""
            if newest and newest != run:
                reboot.append(f"{host}: running {run}, newest installed {newest}")
        elif line.startswith("AUTOUPD "):
            a = line.split()[1]
            if a == "never" or (a.isdigit() and int(a) > AUTOUPD_MAX):
                stalled.append(f"{host}: unattended-upgrades last finished {a if a == 'never' else a + ' days ago'}")
        elif line.startswith("UPG "):
            n, inst, cand, src = (line[4:].split("|") + ["?"] * 4)[:4]
            cls, upstream = classify(src)
            upstream = PKG_UPSTREAM.get(n, upstream)
            if cls not in ("debian", "debian-security") and short_ver(inst) == short_ver(cand):
                # revision-only bump (2.4.2-3 -> 2.4.2-4): the upstream tag date does not date this build.
                # containerd.io -4 (2026-11-13) rebundled runc 1.5.3 released the day before; grade from first sight.
                upstream = None
            v, rel, age = verdict_for(cls, upstream, cand)
            add(host, n, inst, cand, cls, v, rel, age)

# --- HAOS (os / core / supervisor / add-ons)
ha = read("haos.txt")
def ha_block(name):
    m = re.search(rf"### {re.escape(name)}\n(.*?)(?=\n### |\Z)", ha, re.S)
    return m.group(1) if m else ""
ha_src = {"ha os info": ("haos", "operating-system"), "ha core info": ("core", "core"), "ha supervisor info": ("supervisor", "supervisor")}
for cmd, (comp, repo) in ha_src.items():
    b = ha_block(cmd)
    cur = re.search(r"^version: (\S+)", b, re.M)
    lat = re.search(r"^version_latest: (\S+)", b, re.M)
    if cur and lat and cur.group(1) != lat.group(1):
        v, rel, age = verdict_for("third-party", repo, lat.group(1))
        add("haos", comp, cur.group(1), lat.group(1), "app", v, rel, age)
if not ha.strip() or "PARSE-ERROR" in ha:
    unreachable.append("haos: guest-agent query failed")
# add-ons: blocks under "addons:" with slug/version/version_latest/update_available
sup = ha_block("ha supervisor info")
cur_slug = None; vers = {}
for line in sup.splitlines():
    m = re.match(r"\s*-?\s*(slug|version|version_latest|update_available|name): (.*)$", line)
    if not m: continue
    k, v = m.group(1), m.group(2).strip()
    if k == "name": cur_slug = v; vers[cur_slug] = {}
    elif cur_slug is not None: vers[cur_slug][k] = v
for slug, d in vers.items():
    if d.get("update_available") == "true":
        add("haos", f"addon:{d.get('slug', slug)}", d.get("version", "?"), d.get("version_latest", "?"), "app", "unknown-age")

# --- thirdparty images vs upstream
img_repo = {"open-webui": "open-webui", "postiz": "postiz-app", "kuma": "uptime-kuma"}
for line in read("thirdparty-images.txt").splitlines():
    try: name, image = line.split(None, 1)
    except ValueError: continue
    tag = image.rsplit(":", 1)[-1] if ":" in image.split("/")[-1] else "latest"
    if tag in ("latest",) or re.fullmatch(r"\d+", tag):
        notes.append(f"thirdparty: {name} runs rolling tag `{image}` (no version pin; every `docker compose pull` takes the newest build, against the hold policy)")
        continue
    repo = img_repo.get(name)
    if not repo: continue
    table, latest = GH[repo]
    if latest and latest[0] != tag.lstrip("v"):
        v, rel, age = verdict_for("third-party", repo, latest[0])
        add("thirdparty", name, tag, latest[0], "app", v, rel, age)

# --- media apps
ma = read("media-apps.txt")
pv = re.search(r'version="(\d+\.\d+\.\d+\.\d+[^"]*)"', ma)  # skip the XML declaration's version="1.0"
if pv and plex_latest and pv.group(1) != plex_latest[0]:
    v, rel, age = verdict_for("third-party", "plex", plex_latest[0])
    add("media", "plex (running)", pv.group(1), plex_latest[0], "app", v, rel, age)
iv = re.search(r'"major":(\d+),"minor":(\d+),"patch":(\d+)', ma)
if iv:
    cur = ".".join(iv.groups()); table, latest = GH["immich"]
    if latest and latest[0] != cur:
        v, rel, age = verdict_for("third-party", "immich", latest[0])
        add("media", "immich", cur, latest[0], "app", v, rel, age)

# --- llm
brew = jload("brew.json", {})
sec_re = re.compile(r"^(openssl|libssh2?|curl|gnutls|openssh|sqlite|libxml2|expat|zlib|nghttp2|python|node|go|git|git-lfs|tailscale|caddy|ca-certificates|libgcrypt|libsodium|wget|rsync)(@[\w.]+)?$")
outdated = (brew.get("formulae") or []) + (brew.get("casks") or [])
ready_f, wait_f, brew_days = [], [], []
for o in outdated:
    name, ver = o.get("name", ""), o.get("current_version") or "?"
    if not sec_re.match(name) or name == "tailscale":  # tailscale has its own dated row below
        continue
    v, age = grade(first_seen("llm", f"brew:{name}", ver))
    text = f"{name} {','.join(o.get('installed_versions', []))}->{ver}"
    (ready_f if v == "ready" else wait_f).append(f"{text} ({age}d)" if v == "ready" else f"{text} {v}")
    brew_days.append(age)
if brew_days:
    undated += 1
    parts = ([f"READY: {'; '.join(ready_f)}"] if ready_f else []) + ([f"WAITING: {'; '.join(wait_f)}"] if wait_f else [])
    oldest = max(brew_days)
    add("llm", "brew (security-relevant)", f"{len(outdated)} outdated", " / ".join(parts), "third-party",
        "ready" if ready_f else f"wait({HOLD - oldest}d)", "per formula", oldest)
su = read("softwareupdate.txt")
llm = read("llm.txt")
mac_cur = re.search(r"^macos (\S+)", llm, re.M)
for m in re.finditer(r"Title: (macOS [^,]+), Version: ([^,]+),", su):
    major = m.group(2).split(".")[0]
    # one stable component per release line, so 26.7.3 -> 26.7.4 stays the same finding
    add("llm", f"macos-{major}.x", mac_cur.group(1) if mac_cur else "?", m.group(2), "os", "unknown-age")
tapp = re.search(r"tailscale-app (\S+)", llm); tcli = re.search(r"tailscale-cli (\S+)", llm)
ts_latest = GH["tailscale"][1]
if ts_latest:
    for label, m in (("Tailscale.app", tapp), ("tailscale CLI (brew)", tcli)):
        if m and m.group(1) and m.group(1) != ts_latest[0]:
            v, rel, age = verdict_for("third-party", "tailscale", ts_latest[0])
            add("llm", label, m.group(1), ts_latest[0], "third-party", v, rel, age)

# --- CISA KEV, last KEVW days, against the stack
kev = jload("kev.json", {})
stack = re.compile(r"plex|docker|moby|tailscale|immich|home assistant|proxmox|caddy|debian|linux kernel|synology|mikrotik|routeros|apple macos|openssh|openssl|homebrew|open webui|postiz|uptime kuma|searxng|temporal|elasticsearch|postgres|redis|valkey|chrony|wireguard|zigbee", re.I)
kev_hits = []
for v in kev.get("vulnerabilities", []):
    added = v.get("dateAdded", "")
    try:
        if (today - dt.date.fromisoformat(added)).days > KEVW: continue
    except Exception:
        continue
    blob = f"{v.get('vendorProject','')} {v.get('product','')} {v.get('vulnerabilityName','')}"
    if stack.search(blob):
        kev_hits.append(f"{v.get('cveID')} | {v.get('vendorProject')} {v.get('product')} | added {added} | {v.get('shortDescription','')[:140]}")

def save_seen():
    """Entries outlive a day a host was unreachable; they go after SEEN_KEEP_DAYS unseen."""
    if not args.first_seen_out:
        return
    cutoff = (today - dt.timedelta(days=SEEN_KEEP_DAYS)).isoformat()
    kept = {k: v for k, v in SEEN.items() if v.get("last", v["first"]) >= cutoff}
    with open(args.first_seen_out, "w") as f:
        json.dump(kept, f, indent=1, sort_keys=True)

# --- emit (nothing at all when nothing is pending)
if not (pending or reboot or unreachable or stale or kev_hits or notes or stalled):
    save_seen()
    sys.exit(0)

print(f"# infra-updates digest — {now.strftime('%Y-%m-%d %H:%M UTC')} — hold policy {HOLD} days")
print("policy: debian / debian-security = apply-now (vetted; unattended-upgrades should already have taken them on the hosts that have it; pve1 has none). "
      f"third-party / app / os = wait until the upstream release is >= {HOLD} days old, unless a CISA KEV entry below names it. "
      "Verdicts are final: copy them. 'seen <date>' = no upstream date exists, so the age counts from the day this exact version first appeared.")
print()
if pending:
    print("## pending")
    print("host | component | installed | candidate | class | verdict | released | age_days")
    for p in pending:
        print(f"{p['host']} | {p['comp']} | {p['inst']} | {p['cand']} | {p['cls']} | {p['verdict']} | {p['released']} | {p['age']}")
    print()
if reboot:
    print("## reboot pending (newer kernel installed than running)")
    for r in reboot: print(f"- {r}")
    print()
if kev_hits:
    print(f"## CISA KEV entries added in the last {KEVW} days that name something in this stack")
    for k in kev_hits: print(f"- {k}")
    print()
if notes:
    print("## policy notes")
    for n in notes: print(f"- {n}")
    print()
if stale:
    print(f"## stale apt lists (> {STALE} days, the host's refresh timer may be broken)")
    for s in stale: print(f"- {s}")
    print()
if stalled:
    print(f"## automatic updates stalled (> {AUTOUPD_MAX} days without a finished run; security fixes are not being installed)")
    for s in stalled: print(f"- {s}")
    print()
if unreachable:
    print("## unreachable / failed probes")
    for u in unreachable: print(f"- {u}")
    print()
print(f"## counts\npending={len(pending)} ready={sum(1 for p in pending if p['verdict']=='ready')} apply_now={sum(1 for p in pending if p['verdict']=='apply-now')} "
      f"waiting={sum(1 for p in pending if p['verdict'].startswith('wait'))} unknown_age={undated} "
      f"reboot_pending={len(reboot)} kev={len(kev_hits)} unreachable={len(unreachable)} stale_lists={len(stale)} auto_updates_stalled={len(stalled)}")
save_seen()
