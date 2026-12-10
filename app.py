import time
from datetime import datetime, timedelta
from flask import Flask, jsonify, render_template
import datenquelle as dq

app = Flask(__name__)
dq.indexe_anlegen()

@app.route("/")
def startseite():
    return render_template("index.html")

# Replay-Uhr: startet beim Rennstart und stoppt beim Rennende
START = datetime.fromisoformat(dq.rennstart()).replace(tzinfo=None)
ENDE = datetime.fromisoformat(dq.rennende()).replace(tzinfo=None)
uhr = {"echt_start": time.time(), "rennzeit_start": START, "tempo": 1, "pause": False}


def rennzeit():
    if uhr["pause"]:
        return uhr["rennzeit_start"]
    vergangen = (time.time() - uhr["echt_start"]) * uhr["tempo"]
    return min(uhr["rennzeit_start"] + timedelta(seconds=vergangen), ENDE)


def zeit_text():
    return rennzeit().strftime("%Y-%m-%dT%H:%M:%S")


def uhr_neu_setzen():
    uhr["rennzeit_start"] = rennzeit()
    uhr["echt_start"] = time.time()


@app.route("/api/status")
def status():
    z = zeit_text()
    return jsonify({
        "zeit": z,
        "runde": dq.aktuelle_runde(z),
        "flagge": dq.flagge_bei(z),
        "tempo": uhr["tempo"],
        "pause": uhr["pause"],
        "ende": rennzeit() >= ENDE,
    })


@app.route("/api/rangliste")
def rangliste():
    z = zeit_text()
    con = dq.verbindung()
    fahrer = {n: (k, t, f) for n, k, t, f in con.execute("SELECT nummer, kuerzel, team, farbe FROM fahrer")}
    con.close()

    abstand = {n: (l, v) for n, l, v, _ in dq.abstaende_bei(z)}
    reifen = {n: (r, a) for n, r, a in dq.reifen_bei(z)}

    liste = []
    for nummer, platz, _ in dq.rangliste(z):
        kuerzel, team, farbe = fahrer.get(nummer, ("?", "?", "888888"))
        liste.append({
            "platz": platz,
            "nummer": nummer,
            "kuerzel": kuerzel,
            "team": team,
            "farbe": farbe,
            "abstand_leader": abstand.get(nummer, (None, None))[0],
            "abstand_vorne": abstand.get(nummer, (None, None))[1],
            "reifen": reifen.get(nummer, (None, None))[0],
            "reifenalter": reifen.get(nummer, (None, None))[1],
        })
    return jsonify(liste)


@app.route("/api/karte")
def karte():
    z = zeit_text()
    return jsonify([{"nummer": n, "x": x, "y": y} for n, x, y, _ in dq.orte_bei(z)])


@app.route("/api/wetter")
def wetter():
    w = dq.wetter_bei(zeit_text())
    if w is None:
        return jsonify({})
    luft, strecke, feuchtigkeit, regen, wind, windrichtung = w
    return jsonify({
        "luft": luft,
        "strecke": strecke,
        "feuchtigkeit": feuchtigkeit,
        "regen": bool(regen),
        "wind": wind,
        "windrichtung": windrichtung,
    })


@app.route("/api/meldungen")
def meldungen():
    return jsonify([
        {"runde": r, "kategorie": k, "flagge": f, "text": t, "zeit": d}
        for r, k, f, t, d in dq.meldungen_bei(zeit_text())
    ])


@app.route("/api/runden")
def runden():
    return jsonify(dq.runden_bei(zeit_text()))


@app.route("/api/box")
def box():
    return jsonify([
        {"nummer": n, "runde": r, "boxengasse": b, "standzeit": s, "zeit": d}
        for n, r, b, s, d in dq.boxenstopps_bei(zeit_text())
    ])


@app.route("/api/springen/<int:runde>", methods=["POST"])
def springen(runde):
    # Replay zu einer bestimmten Runde springen
    start = dq.rundenstart(runde)
    if start is None:
        return jsonify({"fehler": f"Runde {runde} gibt es nicht"}), 404
    # +1 Sekunde, damit die Runde sicher schon begonnen hat
    start = datetime.fromisoformat(start).replace(tzinfo=None, microsecond=0)
    uhr["rennzeit_start"] = start + timedelta(seconds=1)
    uhr["echt_start"] = time.time()
    return jsonify({"runde": runde, "zeit": zeit_text()})


@app.route("/api/pause", methods=["POST"])
def pause():
    uhr_neu_setzen()
    uhr["pause"] = not uhr["pause"]
    return jsonify({"pause": uhr["pause"]})


@app.route("/api/tempo/<int:wert>", methods=["POST"])
def tempo(wert):
    uhr_neu_setzen()
    uhr["tempo"] = wert
    return jsonify({"tempo": wert})


if __name__ == "__main__":
    # host="0.0.0.0" -> auch von anderen Geräten (z.B. Raspberry Pi) erreichbar
    app.run(host="0.0.0.0", debug=True)
