"""Looking after the PC: safety, network, errors, disks, what starts by itself.

Everything here only reads. What is wrong is said with the reason and a way to put it right; changing it is a step of its
own that the person allows."""
from __future__ import annotations

import json
import os
import re
import socket
import statistics
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

BAD, NOTE, FINE = "PROBLEM", "LOOK AT", "fine"
_ORDER = {BAD: 0, NOTE: 1, FINE: 2}


def shell(script: str, seconds: float = 25):
    """The answer of a PowerShell query, or None."""
    run = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ErrorActionPreference='SilentlyContinue';$ProgressPreference='SilentlyContinue';"
           f"$r=& {{{script}}};ConvertTo-Json -InputObject $r -Depth 4 -Compress")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", run], capture_output=True, timeout=seconds,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(r.stdout.decode("utf-8", "replace") or "null")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _rows(x) -> list:
    return x if isinstance(x, list) else [] if x is None else [x]


def _gb(n) -> str:
    return f"{(n or 0) / 1024 ** 3:.0f} GB"


# ── safety ──────────────────────────────────────────────────────────────────
def security() -> list[tuple[str, str, str]]:
    d = shell(r"""
$m=Get-MpComputerStatus
@{
 av=@(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | % {@{name=$_.displayName;state=[int]$_.productState}})
 rt=$m.RealTimeProtectionEnabled; age=$m.AntivirusSignatureAge; mode="$($m.AMRunningMode)"; scan=$m.QuickScanAge; tamper=$m.IsTamperProtected
 threats=@(Get-MpThreatDetection | sort InitialDetectionTime -desc | select -first 5 | % {@{when=$_.InitialDetectionTime.ToString('yyyy-MM-dd');what=(Get-MpThreat -ThreatID $_.ThreatID).ThreatName;ok=$_.ActionSuccess}})
 fw=@(Get-NetFirewallProfile | % {@{name="$($_.Name)";on=("$($_.Enabled)" -eq 'True')}})
 uac=(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System').EnableLUA
 rdp=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server').fDenyTSConnections
 boot=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State').UEFISecureBootEnabled
 smb1=(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters').SMB1
 guest=[bool](Get-LocalUser | ? {$_.SID -like '*-501' -and $_.Enabled})
 fix=(Get-HotFix | ? InstalledOn | sort InstalledOn -desc | select -first 1).InstalledOn.ToString('yyyy-MM-dd')
 reboot=(Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired')
 proxy=(Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' | % {if($_.ProxyEnable){$_.ProxyServer}})
 share=@(Get-SmbShare | ? {-not $_.Special} | % {$_.Name})
}""", 40)
    if not isinstance(d, dict):
        return [(NOTE, "Windows did not answer the questions about its protection.", "Look at Windows Security yourself: open_settings(windowsdefender).")]
    out = []
    av = [a["name"] for a in _rows(d.get("av")) if a.get("state", 0) >> 12 & 1]
    if d.get("rt") or av:
        out.append((FINE, f"Virus protection runs: {', '.join(av) or 'Microsoft Defender'}.", ""))
    elif d.get("rt") is False:
        out.append((BAD, "No virus protection is running.", "Windows Security, Virus and threat protection, turn on real-time protection."))
    if d.get("rt") and (d.get("age") or 0) > 7:
        out.append((BAD if d["age"] > 30 else NOTE, f"The virus list is {d['age']} days old.", "Windows Security, Protection updates, Check for updates."))
    for t in _rows(d.get("threats")):
        if t.get("ok") is False:
            out.append((BAD, f"A threat was found on {t['when']} and not removed: {t.get('what')}.", "Windows Security, Protection history, and then a full scan."))
    off = [f["name"] for f in _rows(d.get("fw")) if not f.get("on")]
    if d.get("fw"):
        out.append((BAD, f"The Windows firewall is off for: {', '.join(off)}.", "Windows Security, Firewall, turn it on, unless another firewall does the work.") if off else (FINE, "The firewall is on.", ""))
    if d.get("uac") == 0:
        out.append((BAD, "Programs get administrator rights without asking (UAC is off).", "Search Windows for UAC and set it to the default."))
    if d.get("rdp") == 0:
        out.append((NOTE, "Remote Desktop is on: others can sign in over the network.", "Settings, System, Remote Desktop, off when it is not used."))
    if d.get("smb1") == 1:
        out.append((BAD, "The old and unsafe file sharing SMB 1 is on.", "Windows features, turn SMB 1.0 off."))
    if d.get("guest"):
        out.append((NOTE, "The guest account is on.", "Turn it off when nobody uses it."))
    if d.get("boot") == 0:
        out.append((NOTE, "Secure Boot is off.", "It is turned on in the BIOS; some games ask for it. Only with care."))
    if d.get("proxy"):
        out.append((NOTE, f"All web traffic goes through a proxy: {d['proxy']}.", "If nobody set it up on purpose: Settings, Network, Proxy, off, and a virus scan."))
    if d.get("share"):
        out.append((NOTE, f"Folders shared in the network: {', '.join(d['share'][:6])}.", "Stop sharing what is not needed."))
    if d.get("fix"):
        days = int((time.time() - time.mktime(time.strptime(d["fix"], "%Y-%m-%d"))) / 86400)
        out.append((BAD if days > 90 else NOTE if days > 45 else FINE, f"The last Windows update was {days} days ago.", "Settings, Windows Update, Check for updates." if days > 45 else ""))
    if d.get("reboot"):
        out.append((NOTE, "An update waits for a restart.", "Save everything and restart."))
    out += _ports() + _hosts()
    return out


def _ports() -> list[tuple[str, str, str]]:
    """Programs that other devices can reach."""
    import psutil
    try:
        cons = [c for c in psutil.net_connections("inet") if c.status == psutil.CONN_LISTEN and not c.laddr.ip.startswith(("127.", "::1"))]
    except psutil.Error:
        return []
    usual = {"system", "svchost.exe", "lsass.exe", "services.exe", "wininit.exe", "spoolsv.exe"}
    by: dict[str, set[int]] = {}
    for c in cons:
        try:
            name = psutil.Process(c.pid).name() if c.pid else "?"
        except psutil.Error:
            name = "?"
        if name.lower() not in usual:
            by.setdefault(name, set()).add(c.laddr.port)
    risky = {21: "FTP", 23: "Telnet", 3306: "MySQL", 5432: "PostgreSQL", 6379: "Redis", 27017: "MongoDB", 9200: "Elasticsearch", 5900: "VNC", 1433: "SQL Server", 11434: "Ollama"}
    out = [(NOTE, f"{n} can be reached from the network: {risky[p]} (port {p}).", "Let it listen on 127.0.0.1 only, when no other device needs it.") for n, ps in by.items() for p in ps if p in risky]
    rest = ", ".join(f"{n} ({', '.join(map(str, sorted(ps)[:3]))})" for n, ps in sorted(by.items())[:8])
    return out + ([(FINE, f"Programs that listen in the network, if the firewall lets others in: {rest}.", "")] if rest else [])


def _hosts() -> list[tuple[str, str, str]]:
    try:
        text = open(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\drivers\etc\hosts"), encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    own = [ln.split("#")[0].split() for ln in text.splitlines() if ln.split("#")[0].strip()]
    odd = [x for x in own if len(x) > 1 and x[0] not in ("127.0.0.1", "::1", "0.0.0.0") and not x[1].rstrip(".").endswith((".internal", ".local", ".test", ".ts.net"))]
    return [(NOTE, f"The hosts file sends {len(odd)} names elsewhere, e.g. {odd[0][1]} to {odd[0][0]}.", "Fine when you set it up. Otherwise malware does this to fake sites.")] if odd else []


# ── network ─────────────────────────────────────────────────────────────────
def _reach(host: str, port: int = 443, n: int = 6, wait: float = 1.5) -> list[float]:
    out = []
    for _ in range(n):
        t = time.perf_counter()
        try:
            with socket.create_connection((host, port), wait):
                out.append((time.perf_counter() - t) * 1000)
        except OSError:
            pass
    return out


def network() -> list[tuple[str, str, str]]:
    """Goes from the PC outwards, so that the first thing that fails is the cause."""
    with ThreadPoolExecutor(5) as pool:
        cfg = pool.submit(shell, r"""
$c=Get-NetIPConfiguration | ? {$_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up'} | select -first 1
$g=$c.IPv4DefaultGateway.NextHop
$p=@(Test-Connection $g -Count 4 | % {$_.ResponseTime})
@{name=$c.InterfaceAlias;kind="$($c.NetAdapter.MediaType)";speed="$($c.NetAdapter.LinkSpeed)";ip="$($c.IPv4Address.IPAddress)";gw="$g";ping=$p
 dns=@($c.DNSServer | ? AddressFamily -eq 2 | % {$_.ServerAddresses});down=@(Get-NetAdapter -Physical | ? Status -ne 'Up' | % {"$($_.Name): $($_.Status)"})
 wifi=(netsh wlan show interfaces | Out-String)}""", 30)
        one, two = pool.submit(_reach, "1.1.1.1"), pool.submit(_reach, "8.8.8.8")

        def names():
            t = time.perf_counter()
            try:
                socket.getaddrinfo("www.wikipedia.org", 443)
                return (time.perf_counter() - t) * 1000
            except OSError:
                return None
        dns, site = pool.submit(names), pool.submit(_site)
        d, a, b, look, web = cfg.result() or {}, one.result(), two.result(), dns.result(), site.result()
    out, times = [], a + b
    if not d.get("gw"):
        return [(BAD, "The PC has no connection to a router." + (f" {'; '.join(_rows(d.get('down'))[:4])}." if d.get("down") else ""),
                 "Check the cable or turn Wi-Fi on; then flight mode, then the adapter in Settings, Network.")]
    wifi = (m := re.search(r"(\d{1,3})\s?%", d.get("wifi") or "")) and int(m.group(1))
    over = "Wi-Fi" if "802.11" in d["kind"] else "cable"
    out.append((FINE, f"Connected by {over} ({d['name']}, {d['speed']}), address {d['ip']}, router {d['gw']}.", ""))
    if d["ip"].startswith("169.254."):
        out.append((BAD, "The router gave the PC no address.", "Restart the router; then ipconfig /renew."))
    if over == "Wi-Fi" and wifi and wifi < 55:
        out.append((NOTE, f"The Wi-Fi is weak: {wifi}%.", "Go closer to the router, use 5 GHz nearby or 2.4 GHz far away, or a cable."))
    home = [x for x in _rows(d.get("ping")) if isinstance(x, (int, float))]
    if home and max(home) > 40:
        out.append((NOTE, f"Already the way to the router is slow: up to {max(home):.0f} ms.", "The trouble is at home: Wi-Fi, cable or router, not the provider."))
    if not times:
        out.append((BAD, "The router is reachable, but the internet behind it is not." if home else "Neither the router nor the internet answers.",
                    "Restart the router, wait two minutes. If it stays so, the provider has a fault." if home else "Restart the router and check the cable."))
        return out
    lost = 100 * (12 - len(times)) / 12
    mid, shake = statistics.median(times), (statistics.pstdev(times) if len(times) > 2 else 0)
    if lost > 8:
        out.append((BAD, f"{lost:.0f}% of the connections fail.", "Test with a cable. If it is the same there, it is the line: call the provider with this number."))
    out.append((NOTE if mid > 120 or shake > 60 else FINE, f"Internet answers in {mid:.0f} ms, unsteadiness {shake:.0f} ms.", "Calls and games suffer from that. See what loads in the background." if mid > 120 or shake > 60 else ""))
    if look is None:
        out.append((BAD, "Names of sites are not found (DNS), although the internet works.", f"Now used: {', '.join(_rows(d.get('dns'))) or 'none'}. Set 1.1.1.1 or 8.8.8.8 in Settings, Network, DNS."))
    elif look > 400:
        out.append((NOTE, f"Looking up names is slow: {look:.0f} ms.", "Another DNS server, 1.1.1.1 or 8.8.8.8, opens pages faster."))
    if web == "portal":
        out.append((BAD, "The network wants a sign-in before it lets you out (hotel, cafe).", "Open http://neverssl.com in the browser and sign in there."))
    import psutil
    x = psutil.net_io_counters()
    time.sleep(1)
    y = psutil.net_io_counters()
    down, up = (y.bytes_recv - x.bytes_recv) * 8 / 1e6, (y.bytes_sent - x.bytes_sent) * 8 / 1e6
    if down > 20 or up > 5:
        out.append((NOTE, f"Right now the PC loads {down:.0f} and sends {up:.0f} Mbit per second.", "Something is loading: updates, cloud, games."))
    return out


def _site() -> str:
    import requests
    try:
        r = requests.get("http://www.msftconnecttest.com/connecttest.txt", timeout=6, allow_redirects=False)
        return "ok" if r.text.startswith("Microsoft Connect Test") else "portal"
    except requests.RequestException:
        return ""


# ── what went wrong lately ──────────────────────────────────────────────────
def errors(days: int = 7) -> list[tuple[str, str, str]]:
    d = shell(rf"""
$s=(Get-Date).AddDays(-{int(days)})
@{{sys=@(Get-WinEvent -FilterHashtable @{{LogName='System';Level=1,2;StartTime=$s}} -MaxEvents 400 | % {{@{{src=$_.ProviderName;id=$_.Id;at=$_.TimeCreated.ToString('MM-dd HH:mm')}}}})
 app=@(Get-WinEvent -FilterHashtable @{{LogName='Application';ProviderName='Application Error','Application Hang';StartTime=$s}} -MaxEvents 200 | % {{@{{app="$($_.Properties[0].Value)";mod="$($_.Properties[3].Value)";hang=($_.Id -eq 1002);at=$_.TimeCreated.ToString('MM-dd HH:mm')}}}})
 blue=@(Get-WinEvent -FilterHashtable @{{LogName='System';ProviderName='Microsoft-Windows-WER-SystemErrorReporting';StartTime=$s}} -MaxEvents 10 | % {{"$($_.Properties[0].Value)"}})
 dev=@(Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode<>0 and ConfigManagerErrorCode<>22 and ConfigManagerErrorCode<>45' | % {{@{{name=$_.Name;code=$_.ConfigManagerErrorCode}}}})}}""", 45)
    if not isinstance(d, dict):
        return [(NOTE, "The event log did not answer.", "")]
    out = []
    for b in _rows(d.get("blue"))[:3]:
        code = re.search(r"0x[0-9a-f]{8}", b, re.I)
        out.append((BAD, f"Windows crashed with a blue screen ({code.group(0) if code else b[:40]}).", "Look this code up with web_research; most often a driver, memory or heat."))
    apps = Counter((a["app"], bool(a.get("hang"))) for a in _rows(d.get("app")) if a.get("app"))
    for (name, hang), n in apps.most_common(6):
        last = next(a for a in _rows(d["app"]) if a.get("app") == name)
        out.append((BAD if n > 4 else NOTE, f"{name} {'stopped answering' if hang else 'crashed'} {n} {'time' if n == 1 else 'times'}, last {last['at']}" + (f" in {last['mod']}" if last.get("mod") and not hang else "") + ".",
                    "Update the program; if it goes on, repair or reinstall it." if n > 1 else ""))
    say = {("Microsoft-Windows-Kernel-Power", 41): (BAD, "The PC went off without being shut down", "Power cut, power supply, heat or a crash."),
           ("disk", 7): (BAD, "The disk reported bad blocks", "Back up your files now; then check the disk."), ("disk", 51): (BAD, "The disk had trouble writing", "Back up; check cable and disk."),
           ("disk", 153): (NOTE, "The disk answered late", "Check cable and disk health."), ("Ntfs", 55): (BAD, "The file system is damaged", "Run chkdsk /scan as administrator."),
           ("Microsoft-Windows-WHEA-Logger", 18): (BAD, "The processor or memory reported a fault", "Take overclocking and XMP back; check temperatures."),
           ("Microsoft-Windows-WindowsUpdateClient", 20): (NOTE, "An update could not be installed", "Settings, Windows Update, try again; then the troubleshooter."),
           ("Display", 4101): (NOTE, "The graphics driver stopped and came back", "Update the graphics driver.")}
    seen = Counter((s["src"], s["id"]) for s in _rows(d.get("sys")))
    for k, n in seen.most_common():
        if k in say:
            level, text, do = say[k]
            out.append((level, f"{text}, {n} {'time' if n == 1 else 'times'} in {days} days.", do))
    rest = [(k, n) for k, n in seen.most_common(4) if k not in say and n > 9]
    out += [(NOTE, f"{k[0].replace('Microsoft-Windows-', '')} reports error {k[1]}, {n} times in {days} days.", "Often harmless. Only follow it when something does not work.") for k, n in rest]
    for v in _rows(d.get("dev"))[:5]:
        out.append((NOTE, f"A device does not work: {v.get('name') or 'unknown device'} (code {v.get('code')}).", "Device Manager, update or reinstall its driver."))
    return out or [(FINE, f"No crashes and no serious errors in {days} days.", "")]


# ── room, memory, what starts by itself ─────────────────────────────────────
def health() -> list[tuple[str, str, str]]:
    import psutil
    from . import pilot_skills
    with ThreadPoolExecutor(2) as pool:
        ask = pool.submit(shell, "@(Get-PhysicalDisk | % {$r=$_|Get-StorageReliabilityCounter;@{name=$_.FriendlyName;ok=\"$($_.HealthStatus)\";kind=\"$($_.MediaType)\";wear=$r.Wear;heat=$r.Temperature}})", 25)
        for p in psutil.process_iter():
            try:
                p.cpu_percent()
            except psutil.Error:
                pass
        now = pilot_skills.pc_diagnostics_tool()
        time.sleep(1)
        busy = []
        for p in psutil.process_iter(["name"]):
            try:
                if p.pid and (c := p.cpu_percent() / psutil.cpu_count()) > 8:
                    busy.append((c, p.info["name"]))
            except psutil.Error:
                continue
        disks = _rows(ask.result())
    out = [(FINE, now, "")]
    vm = psutil.virtual_memory()
    if vm.percent > 88:
        out.append((BAD if vm.percent > 95 else NOTE, f"The memory is nearly full: {vm.percent:.0f}%.", "Close programs or browser tabs you do not need."))
    for c, name in sorted(busy, reverse=True)[:3]:
        out.append((NOTE, f"{name} uses {c:.0f}% of the processor.", "Fine when it is working for you; otherwise restart it."))
    for part in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        low = u.free < 15 * 1024 ** 3 or u.percent > 92
        if "fixed" in part.opts:
            out.append((BAD if u.free < 5 * 1024 ** 3 else NOTE if low else FINE, f"{part.device} has {_gb(u.free)} of {_gb(u.total)} free.", "manage_file(large) and (duplicates) show what takes the room; Settings, Storage cleans up." if low else ""))
    for k in disks:
        if k.get("ok") not in ("Healthy", "", None):
            out.append((BAD, f"The disk {k['name']} reports: {k['ok']}.", "Back up everything now and replace the disk."))
        elif (k.get("wear") or 0) > 85:
            out.append((NOTE, f"The disk {k['name']} is worn by {k['wear']}%.", "Keep a backup and plan a new one."))
    days = (time.time() - psutil.boot_time()) / 86400
    if days > 10:
        out.append((NOTE, f"The PC has been running for {days:.0f} days.", "A restart clears up and finishes updates."))
    return out


def startup() -> list[tuple[str, str, str]]:
    d = _rows(shell(r"""@(Get-CimInstance Win32_StartupCommand | % {$c=$_.Command;$p=if($c -match '^"([^"]+)"'){$matches[1]}elseif($c -match '^(.+?\.exe)'){$matches[1]}else{$c}
$p=[Environment]::ExpandEnvironmentVariables($p);@{name=$_.Name;path=$p;there=(Test-Path $p);sign="$((Get-AuthenticodeSignature $p).Status)"}})""", 30))
    if not d:
        return [(FINE, "No programs start with Windows, or Windows did not say.", "")]
    out = [(FINE, f"{len(d)} programs start with Windows: {', '.join(x['name'] for x in d[:20])}.", "")]
    if len(d) > 12:
        out.append((NOTE, "That is a lot and makes the start slow.", "Task Manager, Startup apps: turn off what you do not need at once."))
    for x in d:
        if x.get("there") and x.get("sign") not in ("Valid", "") and re.search(r"\\(temp|downloads|appdata\\roaming)\\", x["path"], re.I):
            out.append((NOTE, f"{x['name']} starts from an unusual place and is not signed: {x['path']}.", "If you do not know it, scan the file with Windows Security before you turn it off."))
    return out


AREAS = {"health": health, "security": security, "network": network, "errors": errors, "startup": startup}


def report(area: str = "") -> str:
    """One area, or all of them side by side. What is worst comes first."""
    area = area.strip().lower()
    want = {"": ["health"], "all": list(AREAS), "internet": ["network"], "wifi": ["network"], "crashes": ["errors"], "disk": ["health"], "safety": ["security"]}.get(area) or [a for a in AREAS if a in area]
    if not want:
        return f"Possible: {', '.join(AREAS)}, all."
    with ThreadPoolExecutor(5) as pool:
        jobs = [(a, pool.submit(AREAS[a])) for a in want]
        found = []
        for a, j in jobs:
            try:
                found += j.result()
            except Exception as e:  # noqa: BLE001 - one area must not hide the others
                found.append((NOTE, f"{a} could not be checked: {str(e)[:100]}", ""))
    found.sort(key=lambda f: _ORDER[f[0]])
    bad = sum(f[0] == BAD for f in found)
    return "\n".join([f"Checked: {', '.join(want)}. {bad} problems, {sum(f[0] == NOTE for f in found)} things to look at. Nothing was changed.",
                      *(f"{level}: {text}" + (f" What helps: {do}" if do else "") for level, text, do in found)])
