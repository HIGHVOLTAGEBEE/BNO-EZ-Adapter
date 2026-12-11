"""
BNO-EZ Kompass Tool (PyQt6)

Benoetigt:  pip install PyQt6 pyserial esptool
Die Datei fw.bin (gemergtes Image, Flash-Offset 0x0) liegt im selben Ordner wie dieses Programm.
"""
import sys
import os
import re
import math
import time
import importlib.util
from collections import deque

import serial
import serial.tools.list_ports

from PyQt6.QtCore import (Qt, QThread, pyqtSignal, QTimer, QPointF, QRectF,
                          QProcess, QObject, QEvent)
from PyQt6.QtGui import (QPalette, QPainter, QColor, QPen, QBrush, QFont, QIcon, QPixmap,
                         QPolygonF, QPainterPath, QCursor)
from PyQt6.QtWidgets import (QApplication, QWidget, QMainWindow, QVBoxLayout,
                             QHBoxLayout, QGridLayout, QLabel, QPushButton,
                             QComboBox, QLineEdit, QFrame, QDialog, QPlainTextEdit,
                             QProgressBar, QMessageBox, QListWidget, QTextBrowser,
                             QToolTip, QSizePolicy)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
FW_FILE = (os.path.join(os.path.dirname(sys.executable), "fw.bin")
           if getattr(sys, "frozen", False) and os.path.isfile(os.path.join(os.path.dirname(sys.executable), "fw.bin"))
           else os.path.join(BUNDLE_DIR, "fw.bin"))
APP_ICON_FILE = os.path.join(BUNDLE_DIR, "kompass.png")
FW_DEFAULT_EXPECTED = (2, 0, 0)
FLASH_OFFSET = "0x0"
FLASH_BAUD = "921600"
HOVER_DELAY_MS = 1200

RE_H = re.compile(r"H:(-?\d+)\s+R:(-?[\d.]+)\s+Z:(-?[\d.]+)\s+S:(\d+)")
RE_FW = re.compile(r"BNO-EZ-FW:(\d+)\.(\d+)\.(\d+)")

# =====================================================================
#  Sprachen
# =====================================================================
LANG = "de"

TR = {
    "de": {
        "app_title": "BNO-EZ Kompass Tool",
        "port": "Port", "baud": "Baud", "connect": "Verbinden", "disconnect": "Trennen",
        "zero": "Zero setzen", "reset": "Zero zurücksetzen", "flash": "Firmware flashen",
        "help": "Hilfe", "heading": "RICHTUNG", "raw": "ROHWERT", "zero_off": "NULLPUNKT",
        "status": "STATUS", "firmware": "FIRMWARE",
        "st_disc": "Nicht verbunden", "st_conn": "Verbunden mit {p}", "st_nodata": "Keine Daten",
        "s0": "Kompass OK", "s1": "Kompass nicht initialisiert",
        "s2": "Kompass liefert keine Daten", "s3": "I2C-Problem zum Master",
        "s_unknown": "Unbekannter Status",
        "fw_checking": "wird geprüft ...", "fw_ok": "{v} (aktuell)", "fw_old": "{v} (veraltet)",
        "fw_unknown": "unbekannt (alt)", "fw_none": "--",
        "banner_old": "Die Software auf dem Kompass ist veraltet (gefunden: {f}, aktuell: {n}). Bitte neu flashen.",
        "banner_btn": "Jetzt flashen",
        "err_port": "Kein Port ausgewählt.", "err_baud": "Ungültige Baudrate.",
        "err_open": "Verbindungsfehler: {e}", "lost": "Verbindung verloren: {e}",
        "disconnected_msg": "Getrennt.",
        "tip_port": "Wählt den COM-Port des ESP32-S3. Der Port wird auch zum Flashen verwendet.",
        "tip_refresh": "Hilft, den Kompass zu finden: Du ziehst ihn ab, steckst ihn wieder an, und das Programm wählt den neuen Port automatisch und verbindet sich.",
        "find_port": "Port suchen",
        "fp_title": "Port suchen",
        "fp_step1": "Schritt 1 von 2: Ziehe den Kompass jetzt vom USB-Anschluss ab. Klicke danach auf Weiter.",
        "fp_step2": "Schritt 2 von 2: Stecke den Kompass jetzt wieder an. Das Programm sucht nach einem neuen Port und verbindet sich automatisch, sobald er erscheint.",
        "fp_found": "Neuer Port erkannt: {p}",
        "tip_baud": "Baudrate der seriellen Verbindung. Die Firmware nutzt 1000000.",
        "tip_connect": "Öffnet die serielle Verbindung und zeigt die Live-Daten des Kompasses.",
        "tip_disconnect": "Schließt die serielle Verbindung.",
        "tip_zero": "Setzt die aktuelle Richtung als 0 Grad. Der Master-Wert und die LED folgen sofort.",
        "tip_reset": "Setzt den Nullpunkt zurück. Es gilt wieder die absolute Richtung des Sensors.",
        "tip_flash": "Schreibt die Datei fw.bin auf den ausgewählten ESP32-S3. Dabei geht die alte Firmware verloren.",
        "tip_help": "Öffnet die Schritt-für-Schritt-Hilfe zum Testen und Neuflashen eines Kompasses.",
        "tip_lang": "Wechselt die Sprache der Oberfläche zwischen Deutsch und Englisch.",
        "tip_compass": "Zeigt die aktuelle Richtung. N ist 0 Grad nach dem gesetzten Nullpunkt.",
        "tip_graph": "Verlauf der letzten Messwerte von 0 bis 360 Grad.",
        "tip_banner_btn": "Öffnet den Flasher, um die aktuelle Firmware aus fw.bin zu schreiben.",
        "cardinals": ["N", "O", "S", "W"],
        "fl_title": "Firmware flashen", "fl_cancel": "Abbrechen", "fl_close": "Schließen",
        "fl_confirm": "Den Kompass an {p} mit fw.bin neu flashen?\nDie vorhandene Firmware wird überschrieben.",
        "fl_nofile": "Die Datei fw.bin wurde nicht gefunden:\n{f}",
        "fl_noesptool": "Das Python-Paket esptool fehlt.\nInstallation: pip install esptool",
        "fl_start": "Starte Flash-Vorgang auf {p} ...", "fl_ok": "Fertig. Firmware erfolgreich geschrieben.",
        "fl_fail": "Fehler beim Flashen (Code {c}).",
        "fl_hint": "Tipp: BOOT-Taste gedrückt halten, USB einstecken bzw. RESET drücken, BOOT loslassen und erneut versuchen.",
        "fl_cancelled": "Abgebrochen.", "fl_err_proc": "Prozess konnte nicht gestartet werden: {e}",
        "fl_noport": "Bitte zuerst einen Port auswählen.",
        "fl_notmerged": "fw.bin ist kein zusammengeführtes Image, sondern nur die App. Bei Offset 0x0 würde sie den Bootloader überschreiben und der ESP32 würde endlos neu starten.\n\nBitte die Datei *.ino.merged.bin verwenden (Arduino IDE: Sketch > Kompilierte Binärdatei exportieren) und als fw.bin ablegen.",
        "fl_badimage": "fw.bin ist keine gültige ESP32-Image-Datei.",
        "h_title": "Hilfe", "h_back": "Zurück", "h_next": "Weiter", "h_close": "Schließen",
        "h_step": "Schritt {a} von {b}",
    },
    "en": {
        "app_title": "BNO-EZ Compass Tool",
        "port": "Port", "baud": "Baud", "connect": "Connect", "disconnect": "Disconnect",
        "zero": "Set zero", "reset": "Reset zero", "flash": "Flash firmware",
        "help": "Help", "heading": "HEADING", "raw": "RAW", "zero_off": "ZERO OFFSET",
        "status": "STATUS", "firmware": "FIRMWARE",
        "st_disc": "Not connected", "st_conn": "Connected to {p}", "st_nodata": "No data",
        "s0": "Compass OK", "s1": "Compass not initialized",
        "s2": "Compass delivers no data", "s3": "I2C problem to master",
        "s_unknown": "Unknown status",
        "fw_checking": "checking ...", "fw_ok": "{v} (up to date)", "fw_old": "{v} (outdated)",
        "fw_unknown": "unknown (old)", "fw_none": "--",
        "banner_old": "The software on the compass is outdated (found: {f}, current: {n}). Please flash it again.",
        "banner_btn": "Flash now",
        "err_port": "No port selected.", "err_baud": "Invalid baud rate.",
        "err_open": "Connection error: {e}", "lost": "Connection lost: {e}",
        "disconnected_msg": "Disconnected.",
        "tip_port": "Selects the COM port of the ESP32-S3. The same port is used for flashing.",
        "tip_refresh": "Helps to find the compass: you unplug it, plug it in again, and the program selects the new port automatically and connects.",
        "find_port": "Find port",
        "fp_title": "Find port",
        "fp_step1": "Step 1 of 2: Unplug the compass from the USB port now. Then click Next.",
        "fp_step2": "Step 2 of 2: Plug the compass in again now. The program looks for a new port and connects automatically as soon as it appears.",
        "fp_found": "New port detected: {p}",
        "tip_baud": "Baud rate of the serial connection. The firmware uses 1000000.",
        "tip_connect": "Opens the serial connection and shows the live compass data.",
        "tip_disconnect": "Closes the serial connection.",
        "tip_zero": "Sets the current heading as 0 degrees. The master value and the LED follow immediately.",
        "tip_reset": "Clears the zero offset. The absolute sensor heading is used again.",
        "tip_flash": "Writes the file fw.bin to the selected ESP32-S3. The old firmware is lost.",
        "tip_help": "Opens the step-by-step help for testing and reflashing a compass.",
        "tip_lang": "Switches the user interface between German and English.",
        "tip_compass": "Shows the current heading. N is 0 degrees after the zero offset.",
        "tip_graph": "History of the latest readings from 0 to 360 degrees.",
        "tip_banner_btn": "Opens the flasher to write the current firmware from fw.bin.",
        "cardinals": ["N", "E", "S", "W"],
        "fl_title": "Flash firmware", "fl_cancel": "Cancel", "fl_close": "Close",
        "fl_confirm": "Flash the compass on {p} with fw.bin?\nThe existing firmware will be overwritten.",
        "fl_nofile": "The file fw.bin was not found:\n{f}",
        "fl_noesptool": "The Python package esptool is missing.\nInstall it with: pip install esptool",
        "fl_start": "Starting flash process on {p} ...", "fl_ok": "Done. Firmware written successfully.",
        "fl_fail": "Flashing failed (code {c}).",
        "fl_hint": "Tip: hold the BOOT button, plug in USB or press RESET, release BOOT and try again.",
        "fl_cancelled": "Cancelled.", "fl_err_proc": "Process could not be started: {e}",
        "fl_noport": "Please select a port first.",
        "fl_notmerged": "fw.bin is not a merged image but only the app. Flashed at offset 0x0 it would overwrite the bootloader and the ESP32 would boot-loop.\n\nPlease use the file *.ino.merged.bin (Arduino IDE: Sketch > Export Compiled Binary) and save it as fw.bin.",
        "fl_badimage": "fw.bin is not a valid ESP32 image file.",
        "h_title": "Help", "h_back": "Back", "h_next": "Next", "h_close": "Close",
        "h_step": "Step {a} of {b}",
    },
}


def T(key, **kw):
    s = TR[LANG].get(key) or TR["en"].get(key, key)
    return s.format(**kw) if kw else s


LED_TABLE_DE = """
<table cellpadding="5" cellspacing="0" border="1" style="border-collapse:collapse;border-color:#4b5563">
<tr><td><b>LED</b></td><td><b>Bedeutung</b></td></tr>
<tr><td>Grün, Helligkeit folgt dem Winkel</td><td>Normalbetrieb (0 Grad = aus, 360 Grad = volle Helligkeit)</td></tr>
<tr><td>Kurz gelb (0,1 s)</td><td>Der Master hat Daten abgefragt</td></tr>
<tr><td>Kurz orange (0,1 s)</td><td>Der Master hat den Kompass auf 0 gesetzt</td></tr>
<tr><td>Rot 0,5 s an, 2 s aus</td><td>Kompass konnte nicht initialisiert werden</td></tr>
<tr><td>Rot 2x kurz (0,2 s), dann Pause</td><td>Kompass lieferte Daten, jetzt nicht mehr</td></tr>
<tr><td>Rot 3x sehr kurz, lange Pause</td><td>Problem mit der I2C-Verbindung zum Master</td></tr>
</table>"""

LED_TABLE_EN = """
<table cellpadding="5" cellspacing="0" border="1" style="border-collapse:collapse;border-color:#4b5563">
<tr><td><b>LED</b></td><td><b>Meaning</b></td></tr>
<tr><td>Green, brightness follows the angle</td><td>Normal operation (0 degrees = off, 360 degrees = full brightness)</td></tr>
<tr><td>Short yellow (0.1 s)</td><td>The master requested data</td></tr>
<tr><td>Short orange (0.1 s)</td><td>The master set the compass to zero</td></tr>
<tr><td>Red 0.5 s on, 2 s off</td><td>Compass could not be initialized</td></tr>
<tr><td>Red 2x short (0.2 s), then pause</td><td>Compass was delivering data, but stopped</td></tr>
<tr><td>Red 3x very short, long pause</td><td>Problem with the I2C connection to the master</td></tr>
</table>"""

HELP = {
    "de": [
        ("Test 1: Kompass anstecken",
         "<h3>Kompass mit dem Computer verbinden</h3>"
         "<p>Stecke den Kompass mit einem USB-Kabel an deinen Computer. Sobald er Strom bekommt, startet er von selbst "
         "und die kleine LED auf dem Kompass beginnt zu leuchten.</p>"
         "<p>Leuchtet die LED grün, ist alles in Ordnung. Blinkt sie rot, hat der Kompass ein Problem. "
         "Was die einzelnen Signale bedeuten, steht in Schritt 4.</p>"),
        ("Test 2: Port auswählen",
         "<h3>Den richtigen Anschluss finden</h3>"
         "<p>Die Liste der Anschlüsse aktualisiert sich automatisch. Meistens taucht dein Kompass dort von selbst auf und du kannst ihn einfach auswählen.</p>"
         "<p>Bist du unsicher, welcher Eintrag es ist, klicke auf <b>Port suchen</b>. Ziehe den Kompass ab, klicke auf <b>Weiter</b> und stecke ihn wieder an. "
         "Das Programm erkennt den neuen Anschluss, wählt ihn aus und verbindet sich sofort. Hängt die Suche, kannst du jederzeit auf <b>Abbrechen</b> klicken.</p>"),
        ("Test 3: Verbinden",
         "<h3>Verbindung herstellen</h3>"
         "<p>Klicke auf <b>Verbinden</b>. Nach ein bis zwei Sekunden zeigt das Programm die aktuelle Richtung, den Rohwert des Sensors, "
         "den Nullpunkt und den Status an. Die Nadel im Kompass bewegt sich und der Verlauf unten wird gezeichnet.</p>"
         "<p>Im Feld <b>Firmware</b> steht die Version der Software auf dem Kompass. "
         "Erscheint ein orangefarbener Hinweis, ist sie veraltet. Dann hilft das Neuflashen (Schritte Flash 1 bis 4).</p>"),
        ("Test 4: LED prüfen", "<h3>Was die LED anzeigt</h3><p>Die LED auf dem Kompass zeigt dir jederzeit, wie es ihm geht:</p>" + LED_TABLE_DE),
        ("Test 5: Kompass drehen",
         "<h3>Richtung testen</h3>"
         "<p>Drehe den Kompass langsam um seine eigene Achse. Die Nadel und der Zahlenwert müssen sich dabei gleichmäßig zwischen 0 und 359 Grad "
         "verändern. Die grüne LED wird heller, je größer der Winkel ist.</p>"
         "<p>Springt der Wert, bleibt er stehen oder zeigt der Status einen Fehler, ist der Kompass vermutlich defekt oder nicht richtig verbunden. "
         "Versuche dann, ihn abzustecken, neu anzustecken und neu zu verbinden. Bleibt der Fehler, flashe ihn neu.</p>"),
        ("Test 6: Nullpunkt testen",
         "<h3>Eine Richtung als Null festlegen</h3>"
         "<p>Richte den Kompass in die Richtung aus, die künftig 0 Grad sein soll, und klicke auf <b>Zero setzen</b>. "
         "Die Richtung springt sofort auf 0. Im Feld Nullpunkt siehst du, welcher Rohwert dafür gemerkt wurde.</p>"
         "<p>Mit <b>Zero zurücksetzen</b> vergisst der Kompass diese Einstellung wieder und zeigt die ursprüngliche Richtung des Sensors an.</p>"),
        ("Flash 1: Kompass auswählen",
         "<h3>Wann du neu flashen solltest</h3>"
         "<p>Flashen heißt, die Software auf dem Kompass zu erneuern. Das ist sinnvoll, wenn das Programm eine veraltete Version meldet "
         "oder der Kompass nicht mehr richtig funktioniert.</p>"
         "<p>Wähle oben im Port-Feld deinen Kompass aus. Du musst vorher nicht auf Trennen klicken, das erledigt das Programm für dich.</p>"),
        ("Flash 2: Flashen starten",
         "<h3>Der rote Button</h3>"
         "<p>Klicke auf den roten Button <b>Firmware flashen</b> und bestätige die Rückfrage. Die alte Software auf dem Kompass wird dabei ersetzt. "
         "Daraufhin öffnet sich ein eigenes Fenster mit einem Ladebalken und einem Protokoll, in dem du jeden Schritt mitverfolgen kannst.</p>"),
        ("Flash 3: Warten",
         "<h3>Nicht unterbrechen</h3>"
         "<p>Warte, bis im Protokoll die Erfolgsmeldung steht und der Ladebalken voll ist. Das dauert meist nur wenige Sekunden. "
         "Ziehe in dieser Zeit weder das USB-Kabel ab, noch schließe das Programm.</p>"
         "<p>Meldet das Protokoll, dass keine Verbindung hergestellt werden konnte: Halte die Taste <b>BOOT</b> auf dem Kompass gedrückt, "
         "stecke das USB-Kabel ein (oder drücke kurz <b>RESET</b>), lasse BOOT los und starte das Flashen erneut.</p>"),
        ("Flash 4: Ergebnis prüfen",
         "<h3>Kontrolle nach dem Flashen</h3>"
         "<p>Schließe das Flash-Fenster. Das Programm verbindet sich nach wenigen Sekunden von selbst wieder mit dem Kompass. "
         "Im Feld <b>Firmware</b> steht jetzt die aktuelle Version und der orangefarbene Hinweis ist verschwunden.</p>"
         "<p>Zur Sicherheit kannst du danach noch einmal die Test-Schritte 4 bis 6 durchgehen.</p>"),
    ],
    "en": [
        ("Test 1: Plug in the compass",
         "<h3>Connect the compass to your computer</h3>"
         "<p>Plug the compass into your computer with a USB cable. As soon as it receives power it starts by itself "
         "and the small LED on the compass lights up.</p>"
         "<p>A green LED means everything is fine. A red blinking LED means the compass has a problem. "
         "What each signal means is explained in step 4.</p>"),
        ("Test 2: Select the port",
         "<h3>Find the right connection</h3>"
         "<p>The list of connections updates automatically. Usually your compass shows up there by itself and you can simply select it.</p>"
         "<p>If you are unsure which entry it is, click <b>Find port</b>. Unplug the compass, click <b>Next</b> and plug it in again. "
         "The program detects the new connection, selects it and connects right away. If the search hangs, you can click <b>Cancel</b> at any time.</p>"),
        ("Test 3: Connect",
         "<h3>Establish the connection</h3>"
         "<p>Click <b>Connect</b>. After a second or two the program shows the current heading, the raw sensor value, "
         "the zero offset and the status. The needle in the compass moves and the history at the bottom is drawn.</p>"
         "<p>The <b>Firmware</b> field shows the version of the software on the compass. "
         "If an orange notice appears, it is outdated. In that case reflashing helps (steps Flash 1 to 4).</p>"),
        ("Test 4: Check the LED", "<h3>What the LED shows</h3><p>The LED on the compass always tells you how it is doing:</p>" + LED_TABLE_EN),
        ("Test 5: Rotate the compass",
         "<h3>Test the heading</h3>"
         "<p>Slowly rotate the compass around its own axis. The needle and the number must change smoothly between 0 and 359 degrees. "
         "The green LED gets brighter the larger the angle is.</p>"
         "<p>If the value jumps, freezes or the status shows an error, the compass is probably defective or not connected properly. "
         "Try unplugging it, plugging it in again and reconnecting. If the error remains, flash it again.</p>"),
        ("Test 6: Test the zero point",
         "<h3>Define a direction as zero</h3>"
         "<p>Point the compass in the direction that should be 0 degrees from now on and click <b>Set zero</b>. "
         "The heading jumps to 0 immediately. The Zero offset field shows which raw value was stored for it.</p>"
         "<p><b>Reset zero</b> makes the compass forget this setting and show the original direction of the sensor again.</p>"),
        ("Flash 1: Select the compass",
         "<h3>When you should reflash</h3>"
         "<p>Flashing means renewing the software on the compass. It makes sense when the program reports an outdated version "
         "or the compass no longer works properly.</p>"
         "<p>Select your compass in the port field at the top. You do not have to click Disconnect first, the program does that for you.</p>"),
        ("Flash 2: Start flashing",
         "<h3>The red button</h3>"
         "<p>Click the red <b>Flash firmware</b> button and confirm the question. The old software on the compass will be replaced. "
         "A separate window with a progress bar and a log then opens, so you can follow every step.</p>"),
        ("Flash 3: Wait",
         "<h3>Do not interrupt</h3>"
         "<p>Wait until the log shows the success message and the progress bar is full. This usually takes only a few seconds. "
         "During that time do not unplug the USB cable and do not close the program.</p>"
         "<p>If the log says that no connection could be established: hold the <b>BOOT</b> button on the compass, "
         "plug in the USB cable (or briefly press <b>RESET</b>), release BOOT and start flashing again.</p>"),
        ("Flash 4: Check the result",
         "<h3>Check after flashing</h3>"
         "<p>Close the flash window. After a few seconds the program reconnects to the compass by itself. "
         "The <b>Firmware</b> field now shows the current version and the orange notice has disappeared.</p>"
         "<p>To be safe you can then go through test steps 4 to 6 once more.</p>"),
    ],
}

# =====================================================================
#  Icons (selbst gezeichnet)
# =====================================================================
def make_icon(kind, color="#ffffff", size=64):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)
    col = QColor(color)
    pen = QPen(col, s * 0.09)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def P(x, y):
        return QPointF(x * s, y * s)

    def arc_arrow(start, span):
        rect = QRectF(.22 * s, .22 * s, .56 * s, .56 * s)
        p.drawArc(rect, int(start * 16), int(span * 16))
        e = math.radians(start + span)
        r = rect.width() / 2
        c = rect.center()
        end = QPointF(c.x() + r * math.cos(e), c.y() - r * math.sin(e))
        sign = 1 if span > 0 else -1
        t = QPointF(-math.sin(e) * sign, -math.cos(e) * sign)
        n = QPointF(-t.y(), t.x())
        tip = QPointF(end.x() + t.x() * .10 * s, end.y() + t.y() * .10 * s)
        a = QPointF(end.x() + n.x() * .10 * s, end.y() + n.y() * .10 * s)
        b = QPointF(end.x() - n.x() * .10 * s, end.y() - n.y() * .10 * s)
        p.setBrush(col)
        p.drawPolygon(QPolygonF([tip, a, b]))
        p.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "refresh":
        arc_arrow(50, 280)
    elif kind == "reset":
        arc_arrow(130, -280)
    elif kind in ("plug", "unplug"):
        p.drawRoundedRect(QRectF(.3 * s, .40 * s, .4 * s, .26 * s), 3, 3)
        p.drawLine(P(.41, .40), P(.41, .18))
        p.drawLine(P(.59, .40), P(.59, .18))
        p.drawLine(P(.5, .66), P(.5, .86))
        if kind == "unplug":
            p.drawLine(P(.16, .16), P(.84, .84))
    elif kind == "search":
        p.drawEllipse(QRectF(.14 * s, .14 * s, .50 * s, .50 * s))
        p.drawLine(P(.60, .60), P(.86, .86))
    elif kind == "zero":
        p.drawEllipse(QRectF(.24 * s, .24 * s, .52 * s, .52 * s))
        p.drawLine(P(.10, .5), P(.34, .5))
        p.drawLine(P(.66, .5), P(.90, .5))
        p.drawLine(P(.5, .10), P(.5, .34))
        p.drawLine(P(.5, .66), P(.5, .90))
    elif kind == "flash":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawPolygon(QPolygonF([P(.58, .06), P(.26, .54), P(.46, .54),
                                 P(.40, .94), P(.74, .44), P(.54, .44)]))
    elif kind == "help":
        p.drawEllipse(QRectF(.10 * s, .10 * s, .80 * s, .80 * s))
        f = QFont("Arial")
        f.setPixelSize(int(s * 0.5))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 0, s, s), Qt.AlignmentFlag.AlignCenter, "?")
    elif kind == "globe":
        p.drawEllipse(QRectF(.12 * s, .12 * s, .76 * s, .76 * s))
        p.drawEllipse(QRectF(.34 * s, .12 * s, .32 * s, .76 * s))
        p.drawLine(P(.12, .5), P(.88, .5))
    elif kind == "compass":
        p.drawEllipse(QRectF(.08 * s, .08 * s, .84 * s, .84 * s))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#dc2626"))
        p.drawPolygon(QPolygonF([P(.5, .18), P(.62, .5), P(.38, .5)]))
        p.setBrush(col)
        p.drawPolygon(QPolygonF([P(.5, .82), P(.62, .5), P(.38, .5)]))
    p.end()
    return QIcon(pm)


def app_icon():
    if os.path.isfile(APP_ICON_FILE):
        return QIcon(APP_ICON_FILE)
    return make_icon("compass")


# =====================================================================
#  Hover-Hilfe (erscheint erst nach langem Hovern)
# =====================================================================
class HoverTip(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.keys = {}
        self.widget = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._show)

    def register(self, widget, key):
        self.keys[widget] = key
        widget.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if obj in self.keys:
            t = ev.type()
            if t == QEvent.Type.Enter:
                self.widget = obj
                self.timer.start(HOVER_DELAY_MS)
            elif t in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide):
                self.timer.stop()
                QToolTip.hideText()
        return False

    def _show(self):
        if self.widget is not None and self.widget in self.keys:
            QToolTip.showText(QCursor.pos(), T(self.keys[self.widget]),
                              self.widget, self.widget.rect(), 8000)


# =====================================================================
#  Firmware-Version aus fw.bin
# =====================================================================
def bundled_version():
    try:
        with open(FW_FILE, "rb") as f:
            data = f.read()
    except OSError:
        return None
    m = re.search(rb"BNO-EZ-FW:(\d+)\.(\d+)\.(\d+)", data)
    return tuple(int(x) for x in m.groups()) if m else None


def expected_version():
    return bundled_version() or FW_DEFAULT_EXPECTED


def vstr(v):
    return ".".join(str(x) for x in v)


def inspect_image(path):
    """merged = Bootloader-Image fuer Offset 0x0, app = reines App-Binary, invalid = kein ESP-Image."""
    try:
        with open(path, "rb") as f:
            head = f.read(32)
    except OSError:
        return "invalid"
    if len(head) < 32 or head[0] != 0xE9:
        return "invalid"
    addr = int.from_bytes(head[24:28], "little")  # Ladeadresse des ersten Segments
    return "app" if 0x3C000000 <= addr < 0x3E000000 else "merged"


# =====================================================================
#  Widgets
# =====================================================================
class CompassWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.heading = 0.0
        self.active = False
        self.labels = ["N", "E", "S", "W"]
        self.setMinimumSize(280, 280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_state(self, heading, active):
        self.heading = float(heading)
        self.active = active
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        r = min(w, h) / 2 - 10
        c = QPointF(w / 2, h / 2)

        p.setPen(QPen(QColor("#3f3f46"), 2))
        p.setBrush(QColor("#0a0a0a"))
        p.drawEllipse(c, r, r)

        for a in range(0, 360, 10):
            long_tick = a % 30 == 0
            ln = r * (0.10 if long_tick else 0.05)
            ang = math.radians(a)
            dx, dy = math.sin(ang), -math.cos(ang)
            p.setPen(QPen(QColor("#ffffff" if long_tick else "#a1a1aa"), 2 if long_tick else 1))
            p.drawLine(QPointF(c.x() + dx * (r - 8), c.y() + dy * (r - 8)),
                       QPointF(c.x() + dx * (r - 8 - ln), c.y() + dy * (r - 8 - ln)))

        f = QFont("Segoe UI")
        f.setPixelSize(int(r * 0.13))
        f.setBold(True)
        p.setFont(f)
        for a, t in zip((0, 90, 180, 270), self.labels):
            ang = math.radians(a)
            x = c.x() + math.sin(ang) * r * 0.74
            y = c.y() - math.cos(ang) * r * 0.74
            p.setPen(QColor("#ef4444" if a == 0 else "#ffffff"))
            p.drawText(QRectF(x - 16, y - 13, 32, 26), Qt.AlignmentFlag.AlignCenter, t)

        p.save()
        p.translate(c)
        p.rotate(self.heading if self.active else 0)
        nl = r * 0.55
        wd = r * 0.07
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ef4444" if self.active else "#52525b"))
        p.drawPolygon(QPolygonF([QPointF(0, -nl), QPointF(wd, 0), QPointF(-wd, 0)]))
        p.setBrush(QColor("#d4d4d8" if self.active else "#3f3f46"))
        p.drawPolygon(QPolygonF([QPointF(0, nl * 0.55), QPointF(wd, 0), QPointF(-wd, 0)]))
        p.restore()

        p.setBrush(QColor("#ffffff"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(c, r * 0.045, r * 0.045)


class GraphWidget(QWidget):
    def __init__(self, maxlen=300):
        super().__init__()
        self.maxlen = maxlen
        self.data = deque(maxlen=maxlen)
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def add(self, v):
        self.data.append(v)
        self.update()

    def clear(self):
        self.data.clear()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#2f2f33"), 1))
        p.setBrush(QColor("#0a0a0a"))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 12, 12)

        rect = QRectF(44, 14, self.width() - 60, self.height() - 30)
        f = QFont("Segoe UI")
        f.setPixelSize(11)
        p.setFont(f)
        for v in (0, 90, 180, 270, 360):
            y = rect.bottom() - v / 360.0 * rect.height()
            p.setPen(QPen(QColor("#27272a"), 1))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(4, y - 8, 34, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(v))

        pts = list(self.data)
        if len(pts) < 2:
            return
        dx = rect.width() / (self.maxlen - 1)
        x0 = rect.right() - (len(pts) - 1) * dx
        path = QPainterPath()
        prev = None
        for i, v in enumerate(pts):
            x = x0 + i * dx
            y = rect.bottom() - v / 360.0 * rect.height()
            if prev is None or abs(v - prev) > 180:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
            prev = v
        p.setPen(QPen(QColor("#60a5fa"), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


class Card(QFrame):
    def __init__(self, with_dot=False):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        self.title = QLabel()
        self.title.setObjectName("cardTitle")
        self.value = QLabel("--")
        self.value.setObjectName("cardValue")
        self.value.setWordWrap(True)
        lay.addWidget(self.title)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.dot = None
        if with_dot:
            self.dot = QFrame()
            self.dot.setFixedSize(12, 12)
            self.set_dot("#9ca3af")
            row.addWidget(self.dot)
        row.addWidget(self.value, 1)
        lay.addLayout(row)

    def set_dot(self, color):
        if self.dot:
            self.dot.setStyleSheet(f"background:{color};border-radius:6px;")


# =====================================================================
#  Serial-Thread
# =====================================================================
class SerialThread(QThread):
    line = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, ser):
        super().__init__()
        self.ser = ser
        self._run = True

    def stop(self):
        self._run = False

    def run(self):
        while self._run:
            try:
                raw = self.ser.readline()
            except Exception as e:
                if self._run:
                    self.failed.emit(str(e))
                break
            if raw:
                self.line.emit(raw.decode(errors="ignore").strip())


# =====================================================================
#  Flash-Dialog
# =====================================================================
class FlashDialog(QDialog):
    def __init__(self, port, fw, parent=None):
        super().__init__(parent)
        self.port, self.fw = port, fw
        self.success = False
        self.running = False
        self.last_step = -1
        self.buf = ""
        self.setWindowTitle(T("fl_title"))
        self.setWindowIcon(make_icon("flash", "#dc2626"))
        self.resize(680, 460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        head = QLabel(f"{T('fl_title')}  -  {port}")
        head.setStyleSheet("font-size:16px;font-weight:700;")
        lay.addWidget(head)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        lay.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        lay.addWidget(self.log, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton(T("fl_cancel"))
        self.btn_cancel.clicked.connect(self.cancel)
        self.btn_close = QPushButton(T("fl_close"))
        self.btn_close.setEnabled(False)
        self.btn_close.clicked.connect(self.accept)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_close)
        lay.addLayout(row)

        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyRead.connect(self.on_output)
        self.proc.finished.connect(self.on_finished)
        self.proc.errorOccurred.connect(self.on_error)
        QTimer.singleShot(150, self.start)

    def add(self, text):
        self.log.appendPlainText(text)

    def start(self):
        self.add(T("fl_start", p=self.port))
        self.bar.setRange(0, 0)  # unbestimmt bis zum ersten Fortschritt
        self.running = True
        args = ["--chip", "esp32s3", "--port", self.port,
                "--baud", FLASH_BAUD, "write_flash", "-z", FLASH_OFFSET, self.fw]
        if getattr(sys, "frozen", False):
            self.proc.start(sys.executable, ["--esptool-worker"] + args)
        else:
            self.proc.start(sys.executable, ["-u", "-m", "esptool"] + args)

    def on_output(self):
        self.buf += bytes(self.proc.readAll()).decode(errors="ignore")
        parts = re.split(r"[\r\n]+", self.buf)
        self.buf = parts.pop()
        for ln in parts:
            self.handle_line(ln.strip())

    def handle_line(self, line):
        if not line:
            return
        m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*%", line)
        if m and "Writing" in line:
            pct = min(100.0, float(m.group(1)))
            if self.bar.maximum() == 0:
                self.bar.setRange(0, 100)
            self.bar.setValue(int(pct))
            step = int(pct // 10)
            if step != self.last_step:
                self.last_step = step
                self.add(line)
            return
        self.add(line)

    def on_finished(self, code, _status):
        if self.buf.strip():
            self.handle_line(self.buf.strip())
            self.buf = ""
        self.running = False
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 100)
        if code == 0:
            self.success = True
            self.bar.setValue(100)
            self.add(T("fl_ok"))
        else:
            self.add(T("fl_fail", c=code))
            self.add(T("fl_hint"))
        self.btn_cancel.setEnabled(False)
        self.btn_close.setEnabled(True)

    def on_error(self, _err):
        if self.proc.state() == QProcess.ProcessState.NotRunning and self.running:
            self.running = False
            self.bar.setRange(0, 100)
            self.add(T("fl_err_proc", e=self.proc.errorString()))
            self.btn_cancel.setEnabled(False)
            self.btn_close.setEnabled(True)

    def cancel(self):
        if self.running:
            self.proc.kill()
            self.add(T("fl_cancelled"))

    def reject(self):
        if self.running:
            return
        super().reject()


# =====================================================================
#  Port-Suche
# =====================================================================
class FindPortDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.found = None
        self.before = set()
        self.setWindowTitle(T("fp_title"))
        self.setWindowIcon(make_icon("search", "#2563eb"))
        self.setModal(True)
        self.resize(480, 230)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(12)
        head = QLabel(T("fp_title"))
        head.setStyleSheet("font-size:16px;font-weight:700;")
        self.text = QLabel(T("fp_step1"))
        self.text.setWordWrap(True)
        self.text.setStyleSheet("font-size:14px;")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(head)
        lay.addWidget(self.text)
        lay.addWidget(self.bar)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_next = QPushButton(T("h_next"))
        self.btn_next.setObjectName("primary")
        self.btn_next.clicked.connect(self.go_next)
        self.btn_cancel = QPushButton(T("fl_cancel"))
        self.btn_cancel.clicked.connect(self.reject)
        row.addWidget(self.btn_next)
        row.addWidget(self.btn_cancel)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.poll)
        self.finished.connect(lambda _r: self.timer.stop())

    @staticmethod
    def ports():
        try:
            return {pt.device for pt in serial.tools.list_ports.comports()}
        except Exception:
            return set()

    def go_next(self):
        self.before = self.ports()
        self.text.setText(T("fp_step2"))
        self.btn_next.setEnabled(False)
        self.bar.show()
        self.timer.start()

    def poll(self):
        now = self.ports()
        new = sorted(now - self.before)
        if new:
            self.found = new[0]
            self.timer.stop()
            self.accept()
            return
        # Ports, die zwischenzeitlich verschwunden sind, zaehlen beim Wiedererscheinen als neu
        self.before &= now


# =====================================================================
#  Hilfe-Dialog
# =====================================================================
class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("h_title"))
        self.setWindowIcon(make_icon("help", "#2563eb"))
        self.resize(820, 520)
        steps = HELP[LANG]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setFixedWidth(230)
        for title, _ in steps:
            self.list.addItem(title)
        self.view = QTextBrowser()
        body.addWidget(self.list)
        body.addWidget(self.view, 1)
        lay.addLayout(body, 1)
        row = QHBoxLayout()
        self.lbl = QLabel()
        self.btn_back = QPushButton(T("h_back"))
        self.btn_next = QPushButton(T("h_next"))
        self.btn_close = QPushButton(T("h_close"))
        row.addWidget(self.lbl)
        row.addStretch(1)
        row.addWidget(self.btn_back)
        row.addWidget(self.btn_next)
        row.addWidget(self.btn_close)
        lay.addLayout(row)
        self.steps = steps
        self.list.currentRowChanged.connect(self.show_step)
        self.btn_back.clicked.connect(lambda: self.list.setCurrentRow(max(0, self.list.currentRow() - 1)))
        self.btn_next.clicked.connect(lambda: self.list.setCurrentRow(min(len(steps) - 1, self.list.currentRow() + 1)))
        self.btn_close.clicked.connect(self.accept)
        self.list.setCurrentRow(0)

    def show_step(self, row):
        if row < 0:
            return
        self.view.setHtml(f"<div style='font-size:14px;color:#ffffff'>{self.steps[row][1]}</div>")
        self.lbl.setText(T("h_step", a=row + 1, b=len(self.steps)))
        self.btn_back.setEnabled(row > 0)
        self.btn_next.setEnabled(row < len(self.steps) - 1)


# =====================================================================
#  Hauptfenster
# =====================================================================
STYLE = """
QWidget{font-family:'Segoe UI','Inter','Helvetica Neue',Arial;font-size:13px;color:#ffffff;}
QMainWindow,QDialog,QMessageBox,#root{background:#000000;}
#card{background:#0a0a0a;border:1px solid #2f2f33;border-radius:12px;}
#cardTitle{color:#ffffff;font-size:11px;font-weight:600;}
#cardValue{color:#ffffff;font-size:20px;font-weight:700;}
QPushButton{background:#141416;border:1px solid #3f3f46;border-radius:8px;padding:8px 14px;font-weight:600;color:#ffffff;}
QPushButton:hover{background:#232327;}
QPushButton:pressed{background:#2f2f35;}
QPushButton:disabled{color:#9ca3af;background:#0a0a0a;border-color:#27272a;}
QPushButton#primary{background:#2563eb;border-color:#2563eb;color:#ffffff;}
QPushButton#primary:hover{background:#1d4ed8;}
QPushButton#danger{background:#dc2626;border-color:#dc2626;color:#ffffff;}
QPushButton#danger:hover{background:#b91c1c;}
QPushButton#iconbtn{padding:6px 8px;}
QComboBox,QLineEdit{background:#0a0a0a;border:1px solid #3f3f46;border-radius:8px;padding:6px 10px;color:#ffffff;selection-background-color:#2563eb;selection-color:#ffffff;}
QComboBox:disabled,QLineEdit:disabled{color:#9ca3af;}
QComboBox::drop-down{border:none;width:22px;}
QComboBox QAbstractItemView{background:#0a0a0a;color:#ffffff;border:1px solid #3f3f46;selection-background-color:#2563eb;selection-color:#ffffff;outline:0;}
#banner{background:#3a1a02;border:1px solid #f59e0b;border-radius:10px;}
#banner QLabel{color:#ffffff;font-weight:600;}
QProgressBar{border:1px solid #3f3f46;border-radius:8px;text-align:center;height:20px;background:#0a0a0a;color:#ffffff;}
QProgressBar::chunk{background:#dc2626;border-radius:7px;}
QPlainTextEdit{background:#000000;color:#ffffff;border:1px solid #2f2f33;font-family:Consolas,'Courier New',monospace;border-radius:8px;padding:6px;}
QListWidget,QTextBrowser{background:#0a0a0a;color:#ffffff;border:1px solid #2f2f33;border-radius:10px;padding:6px;}
QListWidget::item{padding:7px;border-radius:6px;color:#ffffff;}
QListWidget::item:selected{background:#2563eb;color:#ffffff;}
QScrollBar:vertical{background:#000000;width:10px;margin:0;}
QScrollBar::handle:vertical{background:#3f3f46;border-radius:5px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QToolTip{background:#1f2937;color:#ffffff;border:1px solid #4b5563;padding:6px 8px;}
QMessageBox QLabel{color:#ffffff;}
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ser = None
        self.thread = None
        self.last_data = 0.0
        self.got_data = False
        self.status_code = None
        self.fw_ver = None
        self.fw_state = None      # None / ok / old / unknown
        self.fw_tries = 0
        self.tips = HoverTip(self)
        self._ports_cache = None
        self.resize(1000, 760)
        self.setWindowIcon(app_icon())

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 16, 18, 12)
        outer.setSpacing(12)

        # ---- obere Leiste
        top = QFrame()
        top.setObjectName("card")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(8)
        self.lbl_port = QLabel()
        self.cmb_port = QComboBox()
        self.cmb_port.setMinimumWidth(260)
        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(make_icon("search"))
        self.btn_refresh.clicked.connect(self.open_find_port)
        self.lbl_baud = QLabel()
        self.edt_baud = QLineEdit("1000000")
        self.edt_baud.setFixedWidth(100)
        self.btn_connect = QPushButton()
        self.btn_connect.setObjectName("primary")
        self.btn_connect.clicked.connect(self.toggle_connection)
        self.lbl_globe = QLabel()
        self.lbl_globe.setPixmap(make_icon("globe").pixmap(20, 20))
        self.cmb_lang = QComboBox()
        self.cmb_lang.addItem("Deutsch", "de")
        self.cmb_lang.addItem("English", "en")
        self.cmb_lang.currentIndexChanged.connect(self.change_language)
        self.btn_help = QPushButton()
        self.btn_help.setIcon(make_icon("help"))
        self.btn_help.clicked.connect(self.open_help)
        for w in (self.lbl_port, self.cmb_port, self.btn_refresh, self.lbl_baud, self.edt_baud, self.btn_connect):
            tl.addWidget(w)
        tl.addStretch(1)
        for w in (self.lbl_globe, self.cmb_lang, self.btn_help):
            tl.addWidget(w)
        outer.addWidget(top)

        # ---- Banner
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 8, 14, 8)
        self.lbl_banner = QLabel()
        self.lbl_banner.setWordWrap(True)
        self.btn_banner = QPushButton()
        self.btn_banner.setObjectName("danger")
        self.btn_banner.setIcon(make_icon("flash", "#ffffff"))
        self.btn_banner.clicked.connect(self.start_flash)
        bl.addWidget(self.lbl_banner, 1)
        bl.addWidget(self.btn_banner)
        self.banner.hide()
        outer.addWidget(self.banner)

        # ---- Mitte
        mid = QHBoxLayout()
        mid.setSpacing(14)
        self.compass = CompassWidget()
        compass_card = QFrame()
        compass_card.setObjectName("card")
        ccl = QVBoxLayout(compass_card)
        ccl.addWidget(self.compass)
        mid.addWidget(compass_card, 3)

        right = QVBoxLayout()
        right.setSpacing(10)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.card_heading = Card()
        self.card_raw = Card()
        self.card_zero = Card()
        self.card_status = Card(with_dot=True)
        self.card_fw = Card()
        grid.addWidget(self.card_heading, 0, 0)
        grid.addWidget(self.card_raw, 0, 1)
        grid.addWidget(self.card_zero, 1, 0)
        grid.addWidget(self.card_fw, 1, 1)
        grid.addWidget(self.card_status, 2, 0, 1, 2)
        right.addLayout(grid)

        self.btn_zero = QPushButton()
        self.btn_zero.setIcon(make_icon("zero"))
        self.btn_zero.clicked.connect(lambda: self.send("0\n"))
        self.btn_reset = QPushButton()
        self.btn_reset.setIcon(make_icon("reset"))
        self.btn_reset.clicked.connect(lambda: self.send("r\n"))
        self.btn_flash = QPushButton()
        self.btn_flash.setObjectName("danger")
        self.btn_flash.setIcon(make_icon("flash", "#ffffff"))
        self.btn_flash.clicked.connect(self.start_flash)
        brow = QHBoxLayout()
        brow.addWidget(self.btn_zero)
        brow.addWidget(self.btn_reset)
        right.addLayout(brow)
        right.addWidget(self.btn_flash)
        right.addStretch(1)
        mid.addLayout(right, 2)
        outer.addLayout(mid, 3)

        # ---- Graph
        self.graph = GraphWidget()
        outer.addWidget(self.graph, 2)

        self.msg = QLabel()
        outer.addWidget(self.msg)

        # Hover-Hilfen
        for w, k in ((self.cmb_port, "tip_port"), (self.btn_refresh, "tip_refresh"),
                     (self.edt_baud, "tip_baud"), (self.btn_connect, "tip_connect"),
                     (self.btn_zero, "tip_zero"), (self.btn_reset, "tip_reset"),
                     (self.btn_flash, "tip_flash"), (self.btn_help, "tip_help"),
                     (self.cmb_lang, "tip_lang"), (self.lbl_globe, "tip_lang"),
                     (self.compass, "tip_compass"), (self.graph, "tip_graph"),
                     (self.btn_banner, "tip_banner_btn")):
            self.tips.register(w, k)

        # Timer
        self.fw_timer = QTimer(self)
        self.fw_timer.setInterval(900)
        self.fw_timer.timeout.connect(self.fw_tick)
        self.watch = QTimer(self)
        self.watch.setInterval(500)
        self.watch.timeout.connect(self.watchdog)
        self.watch.start()
        self.port_timer = QTimer(self)
        self.port_timer.setInterval(1500)
        self.port_timer.timeout.connect(self.auto_refresh)
        self.port_timer.start()

        self.refresh_ports()
        self.retranslate()
        self.update_connection_ui()

    # ------------------------------------------------------------ Sprache
    def change_language(self):
        global LANG
        LANG = self.cmb_lang.currentData()
        self.retranslate()

    def retranslate(self):
        self.setWindowTitle(T("app_title"))
        self.lbl_port.setText(T("port"))
        self.lbl_baud.setText(T("baud"))
        self.btn_zero.setText(T("zero"))
        self.btn_reset.setText(T("reset"))
        self.btn_flash.setText(T("flash"))
        self.btn_banner.setText(T("banner_btn"))
        self.btn_help.setText(T("help"))
        self.btn_refresh.setText(T("find_port"))
        self.card_heading.title.setText(T("heading"))
        self.card_raw.title.setText(T("raw"))
        self.card_zero.title.setText(T("zero_off"))
        self.card_status.title.setText(T("status"))
        self.card_fw.title.setText(T("firmware"))
        self.compass.labels = T("cardinals")
        self.compass.update()
        self.update_connection_ui()
        self.update_status_ui()
        self.update_fw_ui()

    # ------------------------------------------------------------ Ports
    def refresh_ports(self):
        try:
            ports = [(pt.device, f"{pt.device}  {pt.description}") for pt in serial.tools.list_ports.comports()]
        except Exception:
            return
        if ports == self._ports_cache:
            return
        self._ports_cache = ports
        current = self.cmb_port.currentData()
        self.cmb_port.clear()
        for dev, label in ports:
            self.cmb_port.addItem(label, dev)
        idx = self.cmb_port.findData(current) if current else -1
        if idx >= 0:
            self.cmb_port.setCurrentIndex(idx)

    def auto_refresh(self):
        if self.ser or self.cmb_port.view().isVisible():
            return
        self.refresh_ports()

    def open_find_port(self):
        if self.ser:
            self.disconnect_port()
        self.port_timer.stop()
        dlg = FindPortDialog(self)
        result = dlg.exec()
        self.port_timer.start()
        if result == QDialog.DialogCode.Accepted and dlg.found:
            self.refresh_ports()
            idx = self.cmb_port.findData(dlg.found)
            if idx >= 0:
                self.cmb_port.setCurrentIndex(idx)
            self.msg.setText(T("fp_found", p=dlg.found))
            QTimer.singleShot(800, self.connect_port)  # Port kurz bereit werden lassen

    def update_connection_ui(self):
        if self.ser:
            self.btn_connect.setText(T("disconnect"))
            self.btn_connect.setIcon(make_icon("unplug", "#ffffff"))
            self.cmb_port.setEnabled(False)
            self.msg.setText(T("st_conn", p=self.ser.port))
        else:
            self.btn_connect.setText(T("connect"))
            self.btn_connect.setIcon(make_icon("plug", "#ffffff"))
            self.cmb_port.setEnabled(True)
            if not self.msg.text() or self.msg.text() in (TR["de"]["st_disc"], TR["en"]["st_disc"]):
                self.msg.setText(T("st_disc"))

    # ------------------------------------------------------------ Verbindung
    def toggle_connection(self):
        if self.ser:
            self.disconnect_port()
            self.msg.setText(T("disconnected_msg"))
        else:
            self.connect_port()

    def connect_port(self):
        port = self.cmb_port.currentData()
        if not port:
            self.msg.setText(T("err_port"))
            return
        try:
            baud = int(self.edt_baud.text())
        except ValueError:
            self.msg.setText(T("err_baud"))
            return
        try:
            s = serial.Serial()
            s.port = port
            s.baudrate = baud
            s.timeout = 0.2
            s.dtr = False
            s.rts = False
            s.open()
        except Exception as e:
            self.msg.setText(T("err_open", e=e))
            return
        self.ser = s
        self.got_data = False
        self.last_data = 0.0
        self.fw_ver = None
        self.fw_state = None
        self.fw_tries = 0
        self.status_code = None
        self.graph.clear()
        self.thread = SerialThread(s)
        self.thread.line.connect(self.on_line)
        self.thread.failed.connect(self.on_failed)
        self.thread.start()
        self.fw_timer.start()
        self.update_connection_ui()
        self.update_fw_ui()
        self.update_status_ui()

    def disconnect_port(self):
        self.fw_timer.stop()
        if self.thread:
            self.thread.stop()
            self.thread.wait(1500)
            self.thread = None
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
        self.status_code = None
        self.compass.set_state(0, False)
        self.card_heading.value.setText("--")
        self.card_raw.value.setText("--")
        self.card_zero.value.setText("--")
        self.update_connection_ui()
        self.update_status_ui()
        self.update_fw_ui()

    def on_failed(self, err):
        self.disconnect_port()
        self.msg.setText(T("lost", e=err))

    def send(self, text):
        if self.ser:
            try:
                self.ser.write(text.encode())
            except Exception as e:
                self.on_failed(str(e))

    # ------------------------------------------------------------ Daten
    def on_line(self, line):
        m = RE_H.match(line)
        if m:
            h, raw, z, s = int(m.group(1)), float(m.group(2)), float(m.group(3)), int(m.group(4))
            self.got_data = True
            self.last_data = time.time()
            self.card_heading.value.setText(f"{h}°")
            self.card_raw.value.setText(f"{raw:.1f}°")
            self.card_zero.value.setText(f"{z:.1f}°")
            self.compass.set_state(h, True)
            self.graph.add(h)
            if s != self.status_code:
                self.status_code = s
                self.update_status_ui()
            return
        f = RE_FW.search(line)
        if f:
            self.fw_ver = tuple(int(x) for x in f.groups())
            self.evaluate_fw()

    def watchdog(self):
        if self.ser and self.got_data and time.time() - self.last_data > 2.0:
            self.status_code = -1
            self.update_status_ui()

    def update_status_ui(self):
        c = self.status_code
        if not self.ser:
            self.card_status.value.setText(T("st_disc"))
            self.card_status.set_dot("#9ca3af")
        elif c is None:
            self.card_status.value.setText("--")
            self.card_status.set_dot("#9ca3af")
        elif c == -1:
            self.card_status.value.setText(T("st_nodata"))
            self.card_status.set_dot("#f59e0b")
        elif c == 0:
            self.card_status.value.setText(T("s0"))
            self.card_status.set_dot("#16a34a")
        elif c in (1, 2, 3):
            self.card_status.value.setText(T(f"s{c}"))
            self.card_status.set_dot("#dc2626")
        else:
            self.card_status.value.setText(T("s_unknown"))
            self.card_status.set_dot("#f59e0b")

    # ------------------------------------------------------------ Firmware-Check
    def fw_tick(self):
        if not self.ser:
            self.fw_timer.stop()
            return
        if self.fw_ver is not None:
            self.fw_timer.stop()
            return
        if self.fw_tries < 4:
            self.fw_tries += 1
            self.send("v\n")
            return
        # Keine Antwort auf "v", aber Messdaten kommen: alte Firmware
        if self.got_data:
            self.fw_state = "unknown"
            self.update_fw_ui()
        self.fw_timer.stop()

    def evaluate_fw(self):
        self.fw_state = "ok" if self.fw_ver >= expected_version() else "old"
        self.fw_timer.stop()
        self.update_fw_ui()

    def update_fw_ui(self):
        st = self.fw_state
        if not self.ser:
            self.card_fw.value.setText(T("fw_none"))
        elif st == "ok":
            self.card_fw.value.setText(T("fw_ok", v=vstr(self.fw_ver)))
        elif st == "old":
            self.card_fw.value.setText(T("fw_old", v=vstr(self.fw_ver)))
        elif st == "unknown":
            self.card_fw.value.setText(T("fw_unknown"))
        else:
            self.card_fw.value.setText(T("fw_checking"))

        if self.ser and st in ("old", "unknown"):
            found = vstr(self.fw_ver) if self.fw_ver else T("fw_unknown")
            self.lbl_banner.setText(T("banner_old", f=found, n=vstr(expected_version())))
            self.banner.show()
        else:
            self.banner.hide()

    # ------------------------------------------------------------ Hilfe / Flash
    def open_help(self):
        HelpDialog(self).exec()

    def start_flash(self):
        port = self.cmb_port.currentData()
        if self.ser:
            port = self.ser.port
        if not port:
            QMessageBox.information(self, T("fl_title"), T("fl_noport"))
            return
        if not os.path.isfile(FW_FILE):
            QMessageBox.warning(self, T("fl_title"), T("fl_nofile", f=FW_FILE))
            return
        if not getattr(sys, "frozen", False) and importlib.util.find_spec("esptool") is None:
            QMessageBox.warning(self, T("fl_title"), T("fl_noesptool"))
            return
        kind = inspect_image(FW_FILE)
        if kind == "invalid":
            QMessageBox.warning(self, T("fl_title"), T("fl_badimage"))
            return
        if kind == "app":
            QMessageBox.warning(self, T("fl_title"), T("fl_notmerged"))
            return
        ans = QMessageBox.question(self, T("fl_title"), T("fl_confirm", p=port),
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ans != QMessageBox.StandardButton.Yes:
            return
        if self.ser:
            self.disconnect_port()
        dlg = FlashDialog(port, FW_FILE, self)
        dlg.exec()
        ok = dlg.success
        QTimer.singleShot(2500, lambda: self.after_flash(port, ok))

    def after_flash(self, port, ok):
        self.refresh_ports()
        idx = self.cmb_port.findData(port)
        if idx >= 0:
            self.cmb_port.setCurrentIndex(idx)
        if ok and idx >= 0 and not self.ser:
            self.connect_port()

    def closeEvent(self, ev):
        self.disconnect_port()
        super().closeEvent(ev)


if __name__ == "__main__":
    if getattr(sys, "frozen", False) and len(sys.argv) > 1 and sys.argv[1] == "--esptool-worker":
        import esptool
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(line_buffering=True)
        sys.exit(esptool.main(sys.argv[2:]))
    app = QApplication(sys.argv)
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in ((QPalette.ColorRole.Window, "#000000"), (QPalette.ColorRole.WindowText, "#ffffff"),
                        (QPalette.ColorRole.Base, "#000000"), (QPalette.ColorRole.AlternateBase, "#0a0a0a"),
                        (QPalette.ColorRole.Text, "#ffffff"), (QPalette.ColorRole.Button, "#141416"),
                        (QPalette.ColorRole.ButtonText, "#ffffff"), (QPalette.ColorRole.ToolTipBase, "#1f2937"),
                        (QPalette.ColorRole.ToolTipText, "#ffffff"), (QPalette.ColorRole.Highlight, "#2563eb"),
                        (QPalette.ColorRole.HighlightedText, "#ffffff"), (QPalette.ColorRole.PlaceholderText, "#9ca3af")):
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor("#9ca3af"))
    app.setPalette(pal)
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
