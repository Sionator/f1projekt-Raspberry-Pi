import sqlite3


def verbindung():
    return sqlite3.connect('f1.db')


def rennstart():
    # Start der 1. Runde (positionen beginnt schon ca. 1 Stunde vor dem Rennen)
    con = verbindung()
    start = con.execute("SELECT MIN(datum) FROM rundenzeiten").fetchone()[0]
    con.close()
    return start


def rennende():
    # Zeitpunkt von "SESSION FINISHED", sonst die letzte Runde
    con = verbindung()
    ende = con.execute(
        "SELECT MIN(datum) FROM meldungen WHERE text = 'SESSION FINISHED'"
    ).fetchone()[0]
    if ende is None:
        ende = con.execute("SELECT MAX(datum) FROM rundenzeiten").fetchone()[0]
    con.close()
    return ende


def indexe_anlegen():
    # Macht die "WHERE datum <= ?"-Abfragen viel schneller
    con = verbindung()
    for tabelle in ["positionen", "abstaende", "ort"]:
        con.execute(f"CREATE INDEX IF NOT EXISTS idx_{tabelle} ON {tabelle} (nummer, datum)")
    for tabelle in ["rundenzeiten", "meldungen", "wetter"]:
        con.execute(f"CREATE INDEX IF NOT EXISTS idx_{tabelle} ON {tabelle} (datum)")
    con.commit()
    con.close()


def rangliste(zeit):
    con = verbindung()
    daten = con.execute("""
        SELECT nummer, platz, MAX(datum)
        FROM positionen
        WHERE datum <= ?
        GROUP BY nummer
        ORDER BY platz
    """, (zeit,)).fetchall()
    con.close()
    return daten


def flagge_bei(zeit):
    con = verbindung()
    meldungen = con.execute("""
        SELECT kategorie, flagge, bereich, text
        FROM meldungen
        WHERE datum <= ?
        ORDER BY datum
    """, (zeit,)).fetchall()
    con.close()

    aktuelle_flagge = "GREEN"
    for kategorie, flagge, bereich, text in meldungen:
        text = text or ""
        # startswith, weil "CHEQUERED FLAG" auch "RED FLAG" enthält
        if text.startswith("RED FLAG") or text == "SESSION ABORTED" or flagge == "RED":
            aktuelle_flagge = "RED"
        elif kategorie == "SessionStatus" and text == "SESSION STARTED":
            aktuelle_flagge = "GREEN"          # Neustart nach roter Flagge
        elif aktuelle_flagge == "RED":
            continue                           # bei Rot zählt nichts anderes
        elif kategorie == "SafetyCar":
            if "VIRTUAL" in text or "VSC" in text:
                aktuelle_flagge = "GREEN" if "ENDING" in text else "VSC"
            elif "DEPLOYED" in text:
                aktuelle_flagge = "SC"
            elif "IN THIS LAP" in text or "ENDING" in text:
                aktuelle_flagge = "GREEN"
        elif kategorie == "Flag" and bereich == "Track":
            aktuelle_flagge = flagge

    if aktuelle_flagge == "CLEAR":
        aktuelle_flagge = "GREEN"
    return aktuelle_flagge

def aktuelle_runde(zeit):
    con = verbindung()
    runde = con.execute("""
        SELECT MAX(runde)
        FROM rundenzeiten
        WHERE datum <= ?
    """, (zeit,)).fetchone()[0]
    con.close()
    return runde or 0   # vor der 1. Runde: 0 statt None

def abstaende_bei(zeit):
    con = verbindung()
    daten = con.execute("""
        SELECT nummer, abstand_leader, abstand_vorne, MAX(datum)
        FROM abstaende
        WHERE datum <= ?
        GROUP BY nummer
    """, (zeit,)).fetchall()
    con.close()
    return daten


def reifen_bei(zeit):
    runde = aktuelle_runde(zeit)
    if runde == 0:
        return []
    con = verbindung()
    daten = con.execute("""
        SELECT nummer, reifen, alter_start, runde_start
        FROM stints
        WHERE runde_start <= ? AND (runde_ende >= ? OR runde_ende IS NULL)
    """, (runde, runde)).fetchall()
    con.close()

    ergebnis = []
    for nummer, reifen, alter_start, runde_start in daten:
        alter = (alter_start or 0) + (runde - runde_start)
        ergebnis.append((nummer, reifen, alter))
    return ergebnis


def orte_bei(zeit):
    con = verbindung()
    daten = con.execute("""
        SELECT nummer, x, y, MAX(datum)
        FROM ort
        WHERE datum <= ?
        GROUP BY nummer
    """, (zeit,)).fetchall()
    con.close()
    return daten
def wetter_bei(zeit):
    con = verbindung()
    w = con.execute("""
        SELECT luft, strecke, feuchtigkeit, regen, wind, windrichtung
        FROM wetter
        WHERE datum <= ?
        ORDER BY datum DESC
        LIMIT 1
    """, (zeit,)).fetchone()
    con.close()
    return w


def meldungen_bei(zeit, anzahl=10):
    # Die letzten Rennleitungs-Meldungen, neueste zuerst
    con = verbindung()
    daten = con.execute("""
        SELECT runde, kategorie, flagge, text, datum
        FROM meldungen
        WHERE datum <= ?
        ORDER BY datum DESC
        LIMIT ?
    """, (zeit, anzahl)).fetchall()
    con.close()
    return daten


def runden_bei(zeit):
    # Pro Fahrer: letzte fertige Runde + persönliche Bestzeit
    # (datum = Rundenstart, fertig ist die Runde erst bei datum + zeit)
    from datetime import datetime, timedelta
    jetzt = datetime.fromisoformat(zeit).replace(tzinfo=None)
    con = verbindung()
    daten = con.execute("""
        SELECT nummer, runde, zeit, datum
        FROM rundenzeiten
        WHERE datum <= ? AND zeit IS NOT NULL
        ORDER BY datum
    """, (zeit,)).fetchall()
    con.close()

    ergebnis = {}
    for nummer, runde, rundenzeit, datum in daten:
        start = datetime.fromisoformat(datum).replace(tzinfo=None)
        if start + timedelta(seconds=rundenzeit) > jetzt:
            continue  # Runde läuft noch
        f = ergebnis.setdefault(nummer, {"nummer": nummer, "beste_zeit": None})
        f["letzte_runde"] = runde
        f["letzte_zeit"] = rundenzeit
        if f["beste_zeit"] is None or rundenzeit < f["beste_zeit"]:
            f["beste_zeit"] = rundenzeit
    return list(ergebnis.values())


def boxenstopps_bei(zeit):
    con = verbindung()
    daten = con.execute("""
        SELECT nummer, runde, boxengasse, standing_time, datum
        FROM box
        WHERE datum <= ? AND boxengasse < 300   -- ohne Wartezeit bei roter Flagge
        ORDER BY datum
    """, (zeit,)).fetchall()
    con.close()
    return daten


def rundenstart(runde):
    # Zeitpunkt, an dem der Leader die Runde beginnt
    con = verbindung()
    start = con.execute(
        "SELECT MIN(datum) FROM rundenzeiten WHERE runde = ?", (runde,)
    ).fetchone()[0]
    con.close()
    return start


if __name__ == "__main__":
    zeit = "2026-09-06T13:30:00"
    print("Start:", rennstart())
    print("Ende:", rennende())
    print("Wetter:", wetter_bei(zeit))
    print("Flagge:", flagge_bei(zeit))
    print("Runde:", aktuelle_runde(zeit))
    print("Rangliste:", rangliste(zeit))
    print("Abstände:", abstaende_bei(zeit))
    print("Reifen:", reifen_bei(zeit))
    print("Orte:", orte_bei(zeit))