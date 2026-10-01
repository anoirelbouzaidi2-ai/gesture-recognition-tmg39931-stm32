import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import serial
import serial.tools.list_ports
import threading
import queue
import re
import sqlite3
from datetime import datetime


class GestureDashboard:
    def __init__(self, root):
        self.root = root
        self.root.title("IHM Professionnelle - TMG39931 Gesture Sensor")
        self.root.geometry("1240x720")
        self.root.minsize(1150, 650)

        self.db_name = "gesture_data.db"
        self.serial_port = None
        self.running = False
        self.paused = False
        self.reader_thread = None
        self.queue = queue.Queue()

        self.theme_mode = 1
        self.current_data = {"gstatus": None, "gflvl": None, "pdata": None, "u": None, "d": None, "l": None, "r": None, "direction": None}
        self.counts = {"UP": 0, "DOWN": 0, "LEFT": 0, "RIGHT": 0, "UNKNOWN": 0}

        self.last_direction = tk.StringVar(value="NO DATA")
        self.connection_status = tk.StringVar(value="Déconnecté")
        self.link_mode = tk.StringVar(value="Zigbee")
        self.link_mode_status = tk.StringVar(value="Mode : ZIGBEE / UART1")

        self.gstatus = tk.StringVar(value="--")
        self.gflvl = tk.StringVar(value="--")
        self.pdata = tk.StringVar(value="--")
        self.u_val = tk.StringVar(value="--")
        self.d_val = tk.StringVar(value="--")
        self.l_val = tk.StringVar(value="--")
        self.r_val = tk.StringVar(value="--")
        self.first_packet = tk.StringVar(value="--")
        self.last_packet = tk.StringVar(value="--")

        self.up_count = tk.StringVar(value="0")
        self.down_count = tk.StringVar(value="0")
        self.left_count = tk.StringVar(value="0")
        self.right_count = tk.StringVar(value="0")
        self.unknown_count = tk.StringVar(value="0")

        self.init_database()
        self.setup_style()
        self.build_ui()
        self.refresh_ports()
        self.root.after(80, self.process_queue)
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)

    # ================= DATABASE =================

    def init_database(self):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS gestures (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                gstatus TEXT,
                gflvl TEXT,
                pdata TEXT,
                u_value TEXT,
                d_value TEXT,
                l_value TEXT,
                r_value TEXT,
                direction TEXT,
                raw_line TEXT
            )
        """)
        conn.commit()
        conn.close()

    def save_to_database(self, raw_line):
        direction = self.current_data.get("direction")
        if direction not in ["UP", "DOWN", "LEFT", "RIGHT"]:
            return

        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO gestures (
                timestamp, gstatus, gflvl, pdata,
                u_value, d_value, l_value, r_value,
                direction, raw_line
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            self.current_data.get("gstatus"),
            self.current_data.get("gflvl"),
            self.current_data.get("pdata"),
            self.current_data.get("u"),
            self.current_data.get("d"),
            self.current_data.get("l"),
            self.current_data.get("r"),
            direction,
            raw_line
        ))
        conn.commit()
        conn.close()

    def show_database_count(self):
        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM gestures")
        count = cursor.fetchone()[0]
        conn.close()
        messagebox.showinfo("Base de données", f"Nombre d'enregistrements: {count}")

    def export_database_csv(self):
        file_path = filedialog.asksaveasfilename(title="Exporter la base SQLite en CSV", defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not file_path:
            return

        conn = sqlite3.connect(self.db_name)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT timestamp, gstatus, gflvl, pdata, u_value, d_value, l_value, r_value, direction, raw_line
            FROM gestures
            ORDER BY id ASC
        """)
        rows = cursor.fetchall()
        conn.close()

        try:
            with open(file_path, "w", encoding="utf-8") as file:
                file.write("timestamp,gstatus,gflvl,pdata,u,d,l,r,direction,raw_line\n")
                for row in rows:
                    clean_row = ["" if item is None else str(item).replace(",", ";") for item in row]
                    file.write(",".join(clean_row) + "\n")
            messagebox.showinfo("Export CSV", "Export terminé avec succès.")
        except OSError as error:
            messagebox.showerror("Erreur export", str(error))

    def show_database_window(self):
        db_window = tk.Toplevel(self.root)
        db_window.title("Contenu de la base de données SQLite")
        db_window.geometry("1150x500")
        db_window.configure(bg=self.colors["bg"])

        columns = ("id", "timestamp", "gstatus", "gflvl", "pdata", "u", "d", "l", "r", "direction", "raw_line")
        headings = {
            "id": "ID", "timestamp": "Timestamp", "gstatus": "GSTATUS", "gflvl": "GFLVL", "pdata": "PDATA",
            "u": "U", "d": "D", "l": "L", "r": "R", "direction": "Direction", "raw_line": "Raw line"
        }
        widths = {"id": 50, "timestamp": 155, "gstatus": 80, "gflvl": 80, "pdata": 80, "u": 60, "d": 60, "l": 60, "r": 60, "direction": 90, "raw_line": 400}

        tree = ttk.Treeview(db_window, columns=columns, show="headings")
        for col in columns:
            tree.heading(col, text=headings[col])
            tree.column(col, width=widths[col], anchor="center")

        scrollbar_y = ttk.Scrollbar(db_window, orient="vertical", command=tree.yview)
        scrollbar_x = ttk.Scrollbar(db_window, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        tree.pack(side="top", fill="both", expand=True, padx=12, pady=(12, 0))
        scrollbar_y.pack(side="right", fill="y")
        scrollbar_x.pack(side="bottom", fill="x", padx=12)

        button_frame = ttk.Frame(db_window, style="Main.TFrame")
        button_frame.pack(fill="x", padx=12, pady=10)

        def refresh_table():
            for item in tree.get_children():
                tree.delete(item)
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, timestamp, gstatus, gflvl, pdata, u_value, d_value, l_value, r_value, direction, raw_line
                FROM gestures
                ORDER BY id DESC
                LIMIT 300
            """)
            rows = cursor.fetchall()
            conn.close()
            for row in rows:
                tree.insert("", "end", values=row)

        def delete_all_records():
            confirm = messagebox.askyesno("Confirmation", "Voulez-vous vraiment supprimer toutes les données de la base ?")
            if not confirm:
                return
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM gestures")
            conn.commit()
            conn.close()
            refresh_table()
            self.add_log("[INFO] Base de données vidée.")

        ttk.Button(button_frame, text="Rafraîchir", command=refresh_table).pack(side="left")
        ttk.Button(button_frame, text="Supprimer tout", command=delete_all_records).pack(side="left", padx=8)
        ttk.Button(button_frame, text="Exporter CSV", command=self.export_database_csv).pack(side="left", padx=8)
        ttk.Button(button_frame, text="Fermer", command=db_window.destroy).pack(side="right")
        refresh_table()

    # ================= GRAPH =================

    def show_history_graph(self):
        graph_window = tk.Toplevel(self.root)
        graph_window.title("Graphique historique des gestes")
        graph_window.geometry("880x560")
        graph_window.minsize(820, 520)
        graph_window.configure(bg=self.colors["bg"])

        ttk.Label(
            graph_window,
            text="Historique graphique des mouvements en fonction du temps",
            style="PanelTitle.TLabel"
        ).pack(anchor="w", padx=18, pady=(16, 8))

        ttk.Label(
            graph_window,
            text="Chronologie des derniers gestes valides stockés dans la base SQLite.",
            style="Subtitle.TLabel"
        ).pack(anchor="w", padx=18, pady=(0, 12))

        canvas_frame = ttk.Frame(graph_window, style="Panel.TFrame", padding=12)
        canvas_frame.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        canvas = tk.Canvas(
            canvas_frame,
            bg=self.colors["panel"],
            highlightthickness=1,
            highlightbackground=self.colors["border"]
        )
        canvas.pack(fill="both", expand=True)

        info_var = tk.StringVar(value="")
        ttk.Label(graph_window, textvariable=info_var, style="Normal.TLabel").pack(anchor="w", padx=18, pady=(0, 8))

        button_frame = ttk.Frame(graph_window, style="Main.TFrame")
        button_frame.pack(fill="x", padx=18, pady=(0, 14))

        current_graph = {"type": "time"}
        direction_colors = {"UP": "#0077cc", "DOWN": "#ff8c00", "LEFT": "#159947", "RIGHT": "#dc2626"}

        def prepare_canvas():
            canvas.delete("all")
            canvas.update_idletasks()
            width = canvas.winfo_width()
            height = canvas.winfo_height()
            if width < 50 or height < 50:
                width = 780
                height = 380
            return width, height

        def get_chronology_from_database(limit=60):
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, direction
                FROM gestures
                WHERE direction IN ('UP', 'DOWN', 'LEFT', 'RIGHT')
                ORDER BY id DESC
                LIMIT ?
            """, (limit,))
            rows = cursor.fetchall()
            conn.close()
            rows.reverse()
            return rows

        def get_counts_from_database():
            result = {"UP": 0, "DOWN": 0, "LEFT": 0, "RIGHT": 0}
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT direction, COUNT(*)
                FROM gestures
                WHERE direction IN ('UP', 'DOWN', 'LEFT', 'RIGHT')
                GROUP BY direction
            """)
            rows = cursor.fetchall()
            conn.close()
            for direction, count in rows:
                if direction in result:
                    result[direction] = count
            return result

        def draw_time_graph():
            current_graph["type"] = "time"
            width, height = prepare_canvas()
            rows = get_chronology_from_database(limit=60)
            n = len(rows)

            if n == 0:
                info_var.set("Aucune donnée dans la base.")
                canvas.create_text(width / 2, height / 2, text="Aucune donnée temporelle disponible", fill=self.colors["normal"], font=("Segoe UI", 16, "bold"))
                return

            last_time, last_direction = rows[-1]
            info_var.set(f"Chronologie : {n} derniers gestes | Dernier geste : {last_direction} à {last_time}")

            margin_left = 90
            margin_right = 35
            margin_top = 45
            margin_bottom = 75
            chart_width = width - margin_left - margin_right
            chart_height = height - margin_top - margin_bottom
            x0 = margin_left
            y0 = margin_top + chart_height
            y_map = {"DOWN": 1, "LEFT": 2, "RIGHT": 3, "UP": 4}
            y_labels = [(1, "DOWN"), (2, "LEFT"), (3, "RIGHT"), (4, "UP")]

            canvas.create_text(width / 2, 20, text="Chronologie des gestes détectés", fill=self.colors["title"], font=("Segoe UI", 14, "bold"))
            canvas.create_line(x0, margin_top, x0, y0, fill=self.colors["normal"], width=2)
            canvas.create_line(x0, y0, width - margin_right, y0, fill=self.colors["normal"], width=2)

            for value, label in y_labels:
                y = y0 - ((value - 1) / 3) * chart_height
                canvas.create_line(x0, y, width - margin_right, y, fill=self.colors["border"], dash=(3, 4))
                canvas.create_text(x0 - 12, y, text=label, fill=self.colors["normal"], font=("Segoe UI", 10, "bold"), anchor="e")

            points = []
            for i, (timestamp, direction) in enumerate(rows):
                x = x0 + chart_width / 2 if n == 1 else x0 + (i / (n - 1)) * chart_width
                y_value = y_map.get(direction, 0)
                if y_value == 0:
                    continue
                y = y0 - ((y_value - 1) / 3) * chart_height
                points.append((x, y, timestamp, direction))

            for i in range(len(points) - 1):
                x1, y1, _, _ = points[i]
                x2, y2, _, _ = points[i + 1]
                canvas.create_line(x1, y1, x2, y2, fill=self.colors["direction"], width=2)

            for x, y, timestamp, direction in points:
                color = direction_colors.get(direction, self.colors["direction"])
                canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=color, outline="white", width=1)

            label_step = max(1, n // 8)
            for i, (x, y, timestamp, direction) in enumerate(points):
                if i % label_step == 0 or i == n - 1:
                    time_label = timestamp[-8:] if len(timestamp) >= 8 else timestamp
                    canvas.create_text(x, y0 + 24, text=time_label, fill=self.colors["normal"], font=("Segoe UI", 8), angle=25)

            legend_x = x0
            legend_y = height - 25
            for direction in ["UP", "DOWN", "LEFT", "RIGHT"]:
                color = direction_colors[direction]
                canvas.create_rectangle(legend_x, legend_y - 6, legend_x + 12, legend_y + 6, fill=color, outline="")
                canvas.create_text(legend_x + 18, legend_y, text=direction, fill=self.colors["normal"], font=("Segoe UI", 9, "bold"), anchor="w")
                legend_x += 90

        def draw_distribution_graph():
            current_graph["type"] = "distribution"
            width, height = prepare_canvas()
            data = get_counts_from_database()
            directions = ["UP", "DOWN", "LEFT", "RIGHT"]
            values = [data[d] for d in directions]
            total = sum(values)
            info_var.set(f"Répartition globale | Total des gestes enregistrés : {total}")

            if total == 0:
                canvas.create_text(width / 2, height / 2, text="Aucune donnée dans la base", fill=self.colors["normal"], font=("Segoe UI", 16, "bold"))
                return

            margin_left = 70
            margin_right = 35
            margin_top = 45
            margin_bottom = 70
            chart_width = width - margin_left - margin_right
            chart_height = height - margin_top - margin_bottom
            x0 = margin_left
            y0 = margin_top + chart_height
            max_value = max(values) if max(values) > 0 else 1

            canvas.create_text(width / 2, 20, text="Nombre total de gestes par direction", fill=self.colors["title"], font=("Segoe UI", 14, "bold"))
            canvas.create_line(x0, margin_top, x0, y0, fill=self.colors["normal"], width=2)
            canvas.create_line(x0, y0, width - margin_right, y0, fill=self.colors["normal"], width=2)

            for i in range(5):
                grid_value = int(max_value * i / 4)
                y = y0 - (chart_height * i / 4)
                canvas.create_line(x0, y, width - margin_right, y, fill=self.colors["border"], dash=(3, 4))
                canvas.create_text(x0 - 10, y, text=str(grid_value), fill=self.colors["normal"], font=("Segoe UI", 9), anchor="e")

            space = chart_width / len(directions)
            bar_width = space * 0.55
            for i, direction in enumerate(directions):
                value = data[direction]
                center_x = x0 + space * i + space / 2
                bar_left = center_x - bar_width / 2
                bar_right = center_x + bar_width / 2
                bar_height = (value / max_value) * chart_height
                bar_top = y0 - bar_height
                canvas.create_rectangle(bar_left, bar_top, bar_right, y0, fill=direction_colors[direction], outline="")
                canvas.create_text(center_x, bar_top - 14, text=str(value), fill=self.colors["value"], font=("Segoe UI", 12, "bold"))
                canvas.create_text(center_x, y0 + 25, text=direction, fill=self.colors["normal"], font=("Segoe UI", 11, "bold"))

        def refresh_current_graph():
            if current_graph["type"] == "distribution":
                draw_distribution_graph()
            else:
                draw_time_graph()

        ttk.Button(button_frame, text="Chronologie temps", command=draw_time_graph).pack(side="left")
        ttk.Button(button_frame, text="Répartition", command=draw_distribution_graph).pack(side="left", padx=8)
        ttk.Button(button_frame, text="Rafraîchir", command=refresh_current_graph).pack(side="left", padx=8)
        ttk.Button(button_frame, text="Fermer", command=graph_window.destroy).pack(side="right")
        canvas.bind("<Configure>", lambda event: refresh_current_graph())
        graph_window.after(200, draw_time_graph)

    # ================= STYLE / THEMES =================

    def setup_style(self):
        if self.theme_mode == 1:
            self.colors = {
                "bg": "#eaf6ff",
                "panel": "#f8fcff",
                "title": "#0b3a66",
                "subtitle": "#2f5f87",
                "normal": "#315a78",
                "value": "#06345c",
                "direction": "#0077cc",
                "button": "#ccecff",
                "button_active": "#a7ddff",
                "combo": "#dff3ff",
                "log_bg": "#f8fcff",
                "log_fg": "#06345c",
                "border": "#9bd8ff",
                "connected": "#15803d",
                "disconnected": "#dc2626"
            }
        else:
            self.colors = {
                "bg": "#0f172a",
                "panel": "#1e293b",
                "title": "#ffffff",
                "subtitle": "#cbd5e1",
                "normal": "#cbd5e1",
                "value": "#ffffff",
                "direction": "#38bdf8",
                "button": "#334155",
                "button_active": "#475569",
                "combo": "#334155",
                "log_bg": "#020617",
                "log_fg": "#e5e7eb",
                "border": "#334155",
                "connected": "#4ade80",
                "disconnected": "#f87171"
            }

        self.root.configure(bg=self.colors["bg"])

        style = ttk.Style()
        style.theme_use("clam")

        style.configure("Main.TFrame", background=self.colors["bg"])
        style.configure("Panel.TFrame", background=self.colors["panel"], relief="flat")

        style.configure(
            "Title.TLabel",
            background=self.colors["bg"],
            foreground=self.colors["title"],
            font=("Segoe UI", 22, "bold")
        )

        style.configure(
            "Subtitle.TLabel",
            background=self.colors["bg"],
            foreground=self.colors["subtitle"],
            font=("Segoe UI", 11)
        )

        style.configure(
            "PanelTitle.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["title"],
            font=("Segoe UI", 13, "bold")
        )

        style.configure(
            "Normal.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["normal"],
            font=("Segoe UI", 10)
        )

        style.configure(
            "Value.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["value"],
            font=("Segoe UI", 16, "bold")
        )

        style.configure(
            "Direction.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["direction"],
            font=("Segoe UI", 44, "bold")
        )

        style.configure(
            "StatusDisconnected.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["disconnected"],
            font=("Segoe UI", 10, "bold")
        )

        style.configure(
            "StatusConnected.TLabel",
            background=self.colors["panel"],
            foreground=self.colors["connected"],
            font=("Segoe UI", 10, "bold")
        )

        style.configure(
            "ModeBig.TLabel",
            background=self.colors["bg"],
            foreground="#0f7a2a",
            font=("Segoe UI", 22, "bold")
        )

        style.configure(
            "ModeSmall.TLabel",
            background=self.colors["bg"],
            foreground=self.colors["subtitle"],
            font=("Segoe UI", 11)
        )

        style.configure(
            "TButton",
            font=("Segoe UI", 10, "bold"),
            padding=7,
            background=self.colors["button"],
            foreground=self.colors["value"]
        )

        style.configure(
            "Action.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(9, 8),
            background=self.colors["button"],
            foreground=self.colors["value"]
        )

        style.map(
            "TButton",
            background=[("active", self.colors["button_active"])],
            foreground=[("active", self.colors["value"])]
        )

        style.map(
            "Action.TButton",
            background=[("active", self.colors["button_active"])],
            foreground=[("active", self.colors["value"])]
        )

        style.configure(
            "TCombobox",
            padding=5,
            fieldbackground="#ffffff",
            background=self.colors["combo"],
            foreground="#111827"
        )

    def change_theme(self):
        if self.theme_mode == 1:
            self.theme_mode = 2
            self.theme_button.configure(text="Couleur claire")
        else:
            self.theme_mode = 1
            self.theme_button.configure(text="Couleur dark")

        self.setup_style()

        if hasattr(self, "log"):
            self.log.configure(
                bg=self.colors["log_bg"],
                fg=self.colors["log_fg"],
                insertbackground=self.colors["log_fg"],
                highlightbackground=self.colors["border"]
            )

        self.add_log("[INFO] Thème changé.")

    def update_link_mode(self, event=None):
        mode = self.link_mode.get()

        if mode == "Zigbee":
            self.link_mode_status.set("MODE : ZIGBEE / UART1")
            if hasattr(self, "baud_box"):
                self.baud_box.set("9600")
        else:
            self.link_mode_status.set("MODE : UART2 / ST-LINK")
            if hasattr(self, "baud_box"):
                self.baud_box.set("115200")

        if self.serial_port and self.serial_port.is_open:
            self.connection_status.set(f"Connecté : {self.port_box.get()} | {mode}")

        if hasattr(self, "log"):
            self.add_log(f"[INFO] Mode sélectionné : {mode}")

    # ================= UI =================

    def build_ui(self):
        main = ttk.Frame(self.root, style="Main.TFrame", padding=18)
        main.pack(fill="both", expand=True)

        header = ttk.Frame(main, style="Main.TFrame")
        header.pack(fill="x", pady=(0, 16))

        header.columnconfigure(0, weight=3)
        header.columnconfigure(1, weight=2)
        header.columnconfigure(2, weight=1)

        header_left = ttk.Frame(header, style="Main.TFrame")
        header_left.grid(row=0, column=0, sticky="nw")

        ttk.Label(
            header_left,
            text="Dashboard Gesture Sensor - TMG39931",
            style="Title.TLabel"
        ).pack(anchor="w")

        ttk.Label(
            header_left,
            text="Interface UART avec sauvegarde SQLite des gestes valides détectés par le STM32.",
            style="Subtitle.TLabel"
        ).pack(anchor="w", pady=(6, 0))

        header_center = ttk.Frame(header, style="Main.TFrame")
        header_center.grid(row=0, column=1, sticky="n", padx=(20, 20))

        ttk.Label(
            header_center,
            textvariable=self.link_mode_status,
            style="ModeBig.TLabel"
        ).pack(anchor="center", pady=(2, 8))

        mode_select_row = ttk.Frame(header_center, style="Main.TFrame")
        mode_select_row.pack(anchor="center")

        ttk.Label(
            mode_select_row,
            text="Mode de liaison",
            style="ModeSmall.TLabel"
        ).pack(side="left", padx=(0, 7))

        self.mode_box = ttk.Combobox(
            mode_select_row,
            width=10,
            state="readonly",
            textvariable=self.link_mode
        )
        self.mode_box["values"] = ("Zigbee", "UART2")
        self.mode_box.set("Zigbee")
        self.mode_box.pack(side="left")
        self.mode_box.bind("<<ComboboxSelected>>", self.update_link_mode)

        header_right = ttk.Frame(header, style="Main.TFrame")
        header_right.grid(row=0, column=2, sticky="ne")

        self.theme_button = ttk.Button(
            header_right,
            text="Couleur dark",
            command=self.change_theme
        )
        self.theme_button.pack(anchor="e", pady=(2, 0))

        self.build_connection_panel(main)

        body = ttk.Frame(main, style="Main.TFrame")
        body.pack(fill="both", expand=True, pady=(14, 0))

        left = ttk.Frame(body, style="Main.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))

        right = ttk.Frame(body, style="Main.TFrame")
        right.pack(side="right", fill="both", expand=True, padx=(8, 0))

        self.build_direction_panel(left)
        self.build_sensor_values_panel(left)
        self.build_counter_panel(left)
        self.build_log_panel(right)

    def panel(self, parent, height=None):
        frame = ttk.Frame(parent, style="Panel.TFrame", padding=16)
        if height:
            frame.configure(height=height)
            frame.pack_propagate(False)
        return frame

    def build_connection_panel(self, parent):
        frame = self.panel(parent)
        frame.pack(fill="x")

        ttk.Label(
            frame,
            text="Connexion série",
            style="PanelTitle.TLabel"
        ).grid(row=0, column=0, columnspan=20, sticky="w", pady=(0, 14))

        ttk.Label(frame, text="Port", style="Normal.TLabel").grid(
            row=1, column=0, padx=(6, 6), sticky="w"
        )

        self.port_box = ttk.Combobox(frame, width=11, state="readonly")
        self.port_box.grid(row=1, column=1, padx=(0, 8), sticky="w")

        ttk.Button(
            frame,
            text="Refresh",
            width=8,
            style="Action.TButton",
            command=self.refresh_ports
        ).grid(row=1, column=2, padx=(0, 7), sticky="w")

        ttk.Label(frame, text="Baud", style="Normal.TLabel").grid(
            row=1, column=3, padx=(0, 6), sticky="w"
        )

        self.baud_box = ttk.Combobox(frame, width=9, state="readonly")
        self.baud_box["values"] = ("9600", "115200", "57600", "38400")
        self.baud_box.set("9600")
        self.baud_box.grid(row=1, column=4, padx=(0, 7), sticky="w")

        self.connect_button = ttk.Button(
            frame,
            text="Connecter",
            width=9,
            style="Action.TButton",
            command=self.toggle_connection
        )
        self.connect_button.grid(row=1, column=5, padx=(0, 8), sticky="w")

        self.pause_button = ttk.Button(
            frame,
            text="Pause",
            width=7,
            style="Action.TButton",
            command=self.toggle_pause
        )
        self.pause_button.grid(row=1, column=6, padx=(0, 8), sticky="w")

        self.status_label = ttk.Label(
            frame,
            textvariable=self.connection_status,
            style="StatusDisconnected.TLabel"
        )
        self.status_label.grid(row=1, column=7, padx=(0, 7), sticky="w")

        ttk.Button(
            frame,
            text="Reset",
            width=7,
            style="Action.TButton",
            command=self.reset_counts
        ).grid(row=1, column=8, padx=(0, 7), sticky="w")

        ttk.Button(
            frame,
            text="DB",
            width=5,
            style="Action.TButton",
            command=self.show_database_window
        ).grid(row=1, column=9, padx=(0, 7), sticky="w")

        ttk.Button(
            frame,
            text="Count",
            width=6,
            style="Action.TButton",
            command=self.show_database_count
        ).grid(row=1, column=10, padx=(0, 7), sticky="w")

        ttk.Button(
            frame,
            text="Graph",
            width=7,
            style="Action.TButton",
            command=self.show_history_graph
        ).grid(row=1, column=11, padx=(0, 7), sticky="w")

        ttk.Button(
            frame,
            text="Export",
            width=7,
            style="Action.TButton",
            command=self.export_database_csv
        ).grid(row=1, column=12, padx=(0, 7), sticky="w")

        frame.columnconfigure(13, weight=1)

    def build_direction_panel(self, parent):
        frame = self.panel(parent, height=170)
        frame.pack(fill="x", pady=(0, 12))
        ttk.Label(frame, text="Direction détectée", style="PanelTitle.TLabel").pack(anchor="w")
        self.direction_label = ttk.Label(frame, textvariable=self.last_direction, style="Direction.TLabel")
        self.direction_label.pack(expand=True)

    def build_sensor_values_panel(self, parent):
        frame = self.panel(parent)
        frame.pack(fill="x", pady=(0, 12))
        ttk.Label(frame, text="Données capteur en temps réel", style="PanelTitle.TLabel").grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 12))

        values = [("GSTATUS", self.gstatus), ("GFLVL", self.gflvl), ("PDATA", self.pdata), ("U", self.u_val), ("D", self.d_val), ("L", self.l_val), ("R", self.r_val)]
        for i, (name, var) in enumerate(values):
            row = 1 + i // 4
            col = (i % 4) * 2
            ttk.Label(frame, text=name, style="Normal.TLabel").grid(row=row, column=col, sticky="e", padx=(5, 4), pady=8)
            ttk.Label(frame, textvariable=var, style="Value.TLabel").grid(row=row, column=col + 1, sticky="w", padx=(4, 18), pady=8)

        ttk.Label(frame, text="Premier paquet valide", style="Normal.TLabel").grid(row=3, column=0, columnspan=2, sticky="w", pady=(18, 4))
        ttk.Label(frame, textvariable=self.first_packet, style="Value.TLabel").grid(row=4, column=0, columnspan=8, sticky="w")
        ttk.Label(frame, text="Dernier paquet valide", style="Normal.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(12, 4))
        ttk.Label(frame, textvariable=self.last_packet, style="Value.TLabel").grid(row=6, column=0, columnspan=8, sticky="w")

    def build_counter_panel(self, parent):
        frame = self.panel(parent)
        frame.pack(fill="x")
        ttk.Label(frame, text="Compteurs de gestes", style="PanelTitle.TLabel").grid(row=0, column=0, columnspan=10, sticky="w", pady=(0, 12))

        counters = [("UP", self.up_count), ("DOWN", self.down_count), ("LEFT", self.left_count), ("RIGHT", self.right_count), ("UNKNOWN", self.unknown_count)]
        for i, (name, var) in enumerate(counters):
            ttk.Label(frame, text=name, style="Normal.TLabel").grid(row=1, column=i * 2, padx=(5, 4))
            ttk.Label(frame, textvariable=var, style="Value.TLabel").grid(row=1, column=i * 2 + 1, padx=(4, 18))

    def build_log_panel(self, parent):
        frame = self.panel(parent)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Terminal UART", style="PanelTitle.TLabel").pack(anchor="w", pady=(0, 10))

        self.log = tk.Text(
            frame,
            bg=self.colors["log_bg"],
            fg=self.colors["log_fg"],
            insertbackground=self.colors["log_fg"],
            font=("Consolas", 10),
            wrap="word",
            relief="flat",
            height=20,
            highlightthickness=1,
            highlightbackground=self.colors["border"]
        )
        self.log.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.log.yview)
        scrollbar.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=scrollbar.set)

        btn_frame = ttk.Frame(parent, style="Main.TFrame")
        btn_frame.pack(fill="x", pady=(10, 0))
        ttk.Button(btn_frame, text="Effacer terminal", style="Action.TButton", command=self.clear_log).pack(side="left")
        ttk.Button(btn_frame, text="Exporter log", style="Action.TButton", command=self.export_log).pack(side="left", padx=10)

    # ================= SERIAL =================

    def refresh_ports(self):
        ports = serial.tools.list_ports.comports()
        names = [p.device for p in ports]
        current = self.port_box.get()
        self.port_box["values"] = names
        if current in names:
            self.port_box.set(current)
        elif names:
            self.port_box.set(names[0])
        else:
            self.port_box.set("")

    def toggle_connection(self):
        if self.serial_port and self.serial_port.is_open:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        port = self.port_box.get()
        baud = self.baud_box.get()

        if not port:
            messagebox.showwarning("Port manquant", "Choisis un port COM.")
            return

        try:
            self.serial_port = serial.Serial(port, int(baud), timeout=0.1)
            self.running = True
            self.paused = False
            self.pause_button.configure(text="Pause")
            self.reader_thread = threading.Thread(target=self.serial_reader, daemon=True)
            self.reader_thread.start()
            self.connection_status.set(f"Connecté : {port} | {self.link_mode.get()}")
            self.status_label.configure(style="StatusConnected.TLabel")
            self.connect_button.configure(text="Déconnecter")
            self.add_log(f"[INFO] Connexion ouverte sur {port} à {baud} bauds. Mode: {self.link_mode.get()}")
        except serial.SerialException as error:
            messagebox.showerror("Erreur série", str(error))

    def disconnect(self):
        self.running = False
        if self.serial_port:
            try:
                self.serial_port.close()
            except serial.SerialException:
                pass
        self.connection_status.set("Déconnecté")
        self.status_label.configure(style="StatusDisconnected.TLabel")
        self.connect_button.configure(text="Connecter")
        self.pause_button.configure(text="Pause")
        self.add_log("[INFO] Connexion fermée.")

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            self.pause_button.configure(text="Resume")
            self.add_log("[INFO] Lecture en pause.")
        else:
            self.pause_button.configure(text="Pause")
            self.add_log("[INFO] Lecture reprise.")

    def serial_reader(self):
        while self.running:
            try:
                if self.serial_port and self.serial_port.is_open:
                    raw = self.serial_port.readline()
                    line = raw.decode(errors="ignore").strip()
                    if line:
                        self.queue.put(line)
            except serial.SerialException as error:
                self.queue.put(f"[ERROR] {error}")
                self.running = False

    # ================= DATA PARSING =================

    def process_queue(self):
        while not self.queue.empty():
            line = self.queue.get()
            if not self.paused:
                self.add_log(line)
                self.parse_line(line)
        self.root.after(80, self.process_queue)

    def parse_line(self, line):
        self.extract_status_values(line)
        self.extract_fifo_values(line)
        self.extract_first_last(line)
        valid_direction = self.extract_direction(line)
        if valid_direction:
            self.save_to_database(line)

    def extract_status_values(self, line):
        gstatus = re.search(r"GSTATUS=0x([0-9A-Fa-f]+)", line)
        gflvl = re.search(r"GFLVL=0x([0-9A-Fa-f]+)", line)
        pdata = re.search(r"PDATA=0x([0-9A-Fa-f]+)", line)

        if gstatus:
            value = "0x" + gstatus.group(1).upper()
            self.gstatus.set(value)
            self.current_data["gstatus"] = value

        if gflvl:
            value = "0x" + gflvl.group(1).upper()
            self.gflvl.set(value)
            self.current_data["gflvl"] = value

        if pdata:
            value = "0x" + pdata.group(1).upper()
            self.pdata.set(value)
            self.current_data["pdata"] = value

    def extract_fifo_values(self, line):
        fifo = re.search(r"U=([0-9A-Fa-f]{1,2})\s+D=([0-9A-Fa-f]{1,2})\s+L=([0-9A-Fa-f]{1,2})\s+R=([0-9A-Fa-f]{1,2})", line)
        if fifo:
            u = "0x" + fifo.group(1).upper()
            d = "0x" + fifo.group(2).upper()
            l = "0x" + fifo.group(3).upper()
            r = "0x" + fifo.group(4).upper()
            self.u_val.set(u)
            self.d_val.set(d)
            self.l_val.set(l)
            self.r_val.set(r)
            self.current_data["u"] = u
            self.current_data["d"] = d
            self.current_data["l"] = l
            self.current_data["r"] = r

    def extract_first_last(self, line):
        pattern = (
            r"FIRST U=([0-9A-Fa-f]{1,2})\s+D=([0-9A-Fa-f]{1,2})\s+"
            r"L=([0-9A-Fa-f]{1,2})\s+R=([0-9A-Fa-f]{1,2})\s+\|\s+"
            r"LAST U=([0-9A-Fa-f]{1,2})\s+D=([0-9A-Fa-f]{1,2})\s+"
            r"L=([0-9A-Fa-f]{1,2})\s+R=([0-9A-Fa-f]{1,2})"
        )
        match = re.search(pattern, line)
        if match:
            first = f"U=0x{match.group(1).upper()}  D=0x{match.group(2).upper()}  L=0x{match.group(3).upper()}  R=0x{match.group(4).upper()}"
            last = f"U=0x{match.group(5).upper()}  D=0x{match.group(6).upper()}  L=0x{match.group(7).upper()}  R=0x{match.group(8).upper()}"
            self.first_packet.set(first)
            self.last_packet.set(last)

    def extract_direction(self, line):
        direction = re.search(r"DIR=([A-Z]+)", line)
        if not direction:
            return False

        value = direction.group(1).upper()
        self.last_direction.set(value)
        self.current_data["direction"] = value
        self.update_direction_color(value)

        if value in self.counts:
            self.counts[value] += 1
        else:
            self.counts["UNKNOWN"] += 1

        self.refresh_counts()
        return value in ["UP", "DOWN", "LEFT", "RIGHT"]

    # ================= HELPERS =================

    def update_direction_color(self, direction):
        if self.theme_mode == 1:
            colors = {"UP": "#0077cc", "DOWN": "#ff8c00", "LEFT": "#159947", "RIGHT": "#dc2626", "UNKNOWN": "#64748b", "NO DATA": "#64748b"}
        else:
            colors = {"UP": "#38bdf8", "DOWN": "#fb923c", "LEFT": "#4ade80", "RIGHT": "#f87171", "UNKNOWN": "#94a3b8", "NO DATA": "#94a3b8"}
        self.direction_label.configure(foreground=colors.get(direction, colors["NO DATA"]))

    def refresh_counts(self):
        self.up_count.set(str(self.counts["UP"]))
        self.down_count.set(str(self.counts["DOWN"]))
        self.left_count.set(str(self.counts["LEFT"]))
        self.right_count.set(str(self.counts["RIGHT"]))
        self.unknown_count.set(str(self.counts["UNKNOWN"]))

    def reset_counts(self):
        for key in self.counts:
            self.counts[key] = 0
        self.refresh_counts()
        self.add_log("[INFO] Compteurs remis à zéro.")

    def add_log(self, text):
        now = datetime.now().strftime("%H:%M:%S")
        self.log.insert("end", f"[{now}] {text}\n")
        self.log.see("end")

    def clear_log(self):
        self.log.delete("1.0", "end")

    def export_log(self):
        file_path = filedialog.asksaveasfilename(title="Sauvegarder le log", defaultextension=".txt", filetypes=[("Fichier texte", "*.txt")])
        if not file_path:
            return
        try:
            with open(file_path, "w", encoding="utf-8") as file:
                file.write(self.log.get("1.0", "end"))
            messagebox.showinfo("Succès", "Log sauvegardé avec succès.")
        except OSError as error:
            messagebox.showerror("Erreur", str(error))

    def close_app(self):
        self.disconnect()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    app = GestureDashboard(window)
    window.mainloop()