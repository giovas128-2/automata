
import tkinter as tk
from tkinter import ttk
import unicodedata
import math
import re
import language_tool_python
import spacy

ALFABETO = "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"
VOCALES = "AEIOU"
LONG_MIN, LONG_MAX = 2, 25


corrector = language_tool_python.LanguageTool("es")
nlp = spacy.load("es_core_news_sm")


CX, CY, RADIO, RN = 260, 260, 215, 13
VELOCIDAD_MS = 600

COLORES = [
    "#38BDF8", "#34D399", "#A78BFA",
    "#F43F5E", "#FBBF24", "#60A5FA"
]

VERDE, ROJO, GRIS = "#10B981", "#EF4444", "#94A3B8"

POS = {}

for i, l in enumerate(ALFABETO):
    ang = -math.pi / 2 + 2 * math.pi * i / len(ALFABETO)
    POS[l] = (
        CX + RADIO * math.cos(ang),
        CY + RADIO * math.sin(ang)
    )

NODOS = {}
CAJAS = {}
animacion_id = None


def normalizar(texto):
    texto = texto.upper().replace("Ñ", "\uE000")
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )
    return texto.replace("\uE000", "Ñ")

def analizador_lexico(texto):
    tokens = []
    palabra = ""
    inicio = 0

    def cerrar_palabra():
        nonlocal palabra

        if palabra:
            tokens.append((palabra, "PALABRA", inicio + 1))
            palabra = ""

    for pos, c in enumerate(texto):
        n = normalizar(c)

        if c.isspace():
            cerrar_palabra()

            if tokens and tokens[-1][1] == "ESPACIO":
                lex, tipo, p = tokens[-1]
                tokens[-1] = (lex + "␣", tipo, p)
            else:
                tokens.append(("␣", "ESPACIO", pos + 1))

        elif n and all(ch in ALFABETO for ch in n):
            if not palabra:
                inicio = pos

            palabra += c

        else:
            cerrar_palabra()
            tokens.append((c, "ERROR", pos + 1))

    cerrar_palabra()

    return tokens


def resumen_lexico(tokens):
    if not tokens:
        return True, ["Sin texto que analizar."]

    palabras = sum(1 for t in tokens if t[1] == "PALABRA")
    espacios = sum(1 for t in tokens if t[1] == "ESPACIO")
    errores = [t for t in tokens if t[1] == "ERROR"]

    lineas = [
        f"{palabras} palabra(s) y {espacios} espacio(s) reconocidos."
    ]

    for lexema, _, pos in errores:
        lineas.append(
            f"Error léxico: el símbolo '{lexema}' (pos. {pos}) "
            f"no pertenece al alfabeto."
        )

    return len(errores) == 0, lineas

def analizador_sintactico(tokens):
    if not tokens:
        return False, ["La consulta está vacía."]

    errores = []

    for lexema, tipo, pos in tokens:
        if tipo == "ERROR":
            errores.append(
                f"el símbolo '{lexema}' en la posición {pos} no es válido."
            )

    if tokens[0][1] != "PALABRA":
        errores.append(
            "la consulta debe comenzar con una palabra válida."
        )

    if errores:
        return False, errores

    return True, [
        "Estructura sintáctica correcta (gramática válida)."
    ]

def analizador_semantico(tokens):

    errores = []
    advertencias = []
    vistas = {}

    palabras = [
        (lexema, pos)
        for lexema, tipo, pos in tokens
        if tipo == "PALABRA"
    ]

    if not palabras:
        return True, [], ["Sin palabras que analizar."]

    texto = " ".join(lexema for lexema, pos in palabras)

    rangos = []
    cursor = 0

    for lexema, pos in palabras:
        inicio = cursor
        fin = inicio + len(lexema)

        rangos.append((inicio, fin, lexema, pos))
        cursor = fin + 1

    try:
        coincidencias = corrector.check(texto)

        for coincidencia in coincidencias:

            inicio = coincidencia.offset

            longitud = getattr(
                coincidencia,
                "error_length",
                getattr(coincidencia, "errorLength", 0)
            )

            fin = inicio + longitud
            fragmento = texto[inicio:fin]

            posicion_original = 1

            for ini, fin_palabra, lexema, pos in rangos:
                if inicio < fin_palabra and fin > ini:
                    posicion_original = pos
                    break

            sugerencias = coincidencia.replacements

            if sugerencias:
                errores.append(
                    f"Error ortográfico en '{fragmento}' "
                    f"(pos. {posicion_original}). "
                    f"Sugerencia: '{sugerencias[0]}'."
                )
            else:
                errores.append(
                    f"Error ortográfico o gramatical en "
                    f"'{fragmento}' (pos. {posicion_original}): "
                    f"{coincidencia.message}"
                )

    except Exception as e:
        advertencias.append(
            f"No fue posible completar la revisión ortográfica: {e}"
        )

    try:
        documento = nlp(texto)

        for entidad in documento.ents:

            if entidad.label_ not in ("PER", "LOC", "ORG", "MISC"):
                continue

            nombre = entidad.text

            if nombre and nombre[0].islower():

                posicion_original = 1

                for ini, fin_palabra, lexema, pos in rangos:
                    if ini <= entidad.start_char < fin_palabra:
                        posicion_original = pos
                        break

                errores.append(
                    f"Nombre propio '{nombre}' "
                    f"(pos. {posicion_original}): "
                    f"debe comenzar con mayúscula."
                )

    except Exception as e:
        advertencias.append(
            f"No fue posible reconocer nombres propios: {e}"
        )

    for lexema, pos in palabras:

        n = normalizar(lexema)

        # Longitud mínima
        if len(n) < LONG_MIN:
            errores.append(
                f"la palabra '{lexema}' (pos. {pos}) "
                f"es demasiado corta (mínimo {LONG_MIN} letras)."
            )


        if len(n) > LONG_MAX:
            errores.append(
                f"la palabra '{lexema}' (pos. {pos}) "
                f"excede {LONG_MAX} letras."
            )

        if not any(c in VOCALES for c in n):
            errores.append(
                f"la palabra '{lexema}' (pos. {pos}) "
                f"no contiene vocales."
            )

        if re.search(r"(.)\1\1", n):
            errores.append(
                f"la palabra '{lexema}' (pos. {pos}) "
                f"repite una letra 3 o más veces seguidas."
            )

        if n in vistas:
            advertencias.append(
                f"la palabra '{lexema}' (pos. {pos}) "
                f"ya apareció en la posición {vistas[n]}."
            )
        else:
            vistas[n] = pos

    errores = list(dict.fromkeys(errores))
    advertencias = list(dict.fromkeys(advertencias))

    return len(errores) == 0, errores, advertencias

def mostrar_en_caja(clave, ok, lineas):
    caja, titulo, nombre = CAJAS[clave]

    color = VERDE if ok else ROJO
    simbolo = "✓" if ok else "✕"

    titulo.config(text=f"{simbolo}  {nombre}", fg=color)

    caja.config(
        highlightbackground=color,
        highlightcolor=color
    )

    caja.delete("1.0", tk.END)
    caja.insert(tk.END, "\n".join(lineas))


def reiniciar_cajas():
    for caja, titulo, nombre in CAJAS.values():

        titulo.config(
            text=f"•  {nombre}",
            fg=GRIS
        )

        caja.config(
            highlightbackground="#334155",
            highlightcolor="#334155"
        )

        caja.delete("1.0", tk.END)


def mostrar_tokens(texto):
    tabla.delete(*tabla.get_children())

    for lexema, tipo, pos in analizador_lexico(texto):
        tabla.insert(
            "",
            tk.END,
            values=(lexema, tipo, pos),
            tags=(tipo,)
        )

def dibujar_base():
    lienzo.delete("all")
    NODOS.clear()

    letras = list(ALFABETO)

    for i, a in enumerate(letras):
        for b in letras[i + 1:]:

            x1, y1 = POS[a]
            x2, y2 = POS[b]

            lienzo.create_line(
                x1, y1, x2, y2,
                fill="#334155",
                width=1
            )

    for l in letras:

        x, y = POS[l]

        NODOS[l] = lienzo.create_oval(
            x - RN, y - RN,
            x + RN, y + RN,
            fill="#1E293B",
            outline="#475569",
            width=2
        )

        lienzo.create_text(
            x, y,
            text=l,
            font=("Segoe UI", 9, "bold"),
            fill="#F8FAFC"
        )


def punto_en_borde(a, b, desvio=0):
    x1, y1 = POS[a]
    x2, y2 = POS[b]

    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)

    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux

    return (
        x1 + ux * RN + px * desvio,
        y1 + uy * RN + py * desvio,
        x2 - ux * RN + px * desvio,
        y2 - uy * RN + py * desvio
    )


def trazar_transicion(a, b, numero, color):

    if a == b:

        x, y = POS[a]

        ox, oy = x - CX, y - CY
        d = math.hypot(ox, oy)

        ox, oy = ox / d, oy / d

        cx = x + ox * (RN + 8)
        cy = y + oy * (RN + 8)

        lienzo.create_oval(
            cx - 10, cy - 10,
            cx + 10, cy + 10,
            outline=color,
            width=3
        )

        lienzo.create_text(
            cx + ox * 18,
            cy + oy * 18,
            text=str(numero),
            font=("Segoe UI", 8, "bold"),
            fill=color
        )

        return

    x1, y1, x2, y2 = punto_en_borde(a, b, desvio=3)

    lienzo.create_line(
        x1, y1, x2, y2,
        fill=color,
        width=3,
        arrow=tk.LAST,
        arrowshape=(12, 14, 5)
    )

    mx, my = (x1 + x2) / 2, (y1 + y2) / 2

    lienzo.create_text(
        mx, my,
        text=str(numero),
        font=("Segoe UI", 9, "bold"),
        fill=color
    )


def animar_recorrido(recorrido):
    global animacion_id

    detener_animacion()
    dibujar_base()

    if not recorrido:
        return

    lienzo.itemconfig(
        NODOS[recorrido[0]],
        fill="#065F46",
        outline=VERDE,
        width=3
    )

    def paso(i):
        global animacion_id

        if i >= len(recorrido) - 1:

            ultimo = recorrido[-1]

            lienzo.itemconfig(
                NODOS[ultimo],
                fill="#78350F",
                outline="#FBBF24",
                width=4
            )

            animacion_id = None
            return

        a, b = recorrido[i], recorrido[i + 1]
        color = COLORES[i % len(COLORES)]

        trazar_transicion(a, b, i + 1, color)

        lienzo.itemconfig(
            NODOS[b],
            fill="#1E40AF",
            outline="#60A5FA",
            width=3
        )

        animacion_id = ventana.after(
            VELOCIDAD_MS,
            lambda: paso(i + 1)
        )

    animacion_id = ventana.after(
        VELOCIDAD_MS,
        lambda: paso(0)
    )


def detener_animacion():
    global animacion_id

    if animacion_id is not None:
        ventana.after_cancel(animacion_id)
        animacion_id = None

def procesar():

    texto_raw = entrada.get()

    tokens = analizador_lexico(texto_raw)
    mostrar_tokens(texto_raw)

    lexico_ok, lineas_lex = resumen_lexico(tokens)

    mostrar_en_caja(
        "lexico",
        lexico_ok,
        lineas_lex
    )

    sintaxis_valida, mensajes_sintaxis = analizador_sintactico(tokens)

    if sintaxis_valida:
        lineas_sin = [mensajes_sintaxis[0]]
    else:
        lineas_sin = [
            f"Error sintáctico {i}: {msg}"
            for i, msg in enumerate(mensajes_sintaxis, start=1)
        ]

    mostrar_en_caja(
        "sintactico",
        sintaxis_valida,
        lineas_sin
    )

    semantica_valida, errores_sem, avisos_sem = analizador_semantico(tokens)

    if not any(t[1] == "PALABRA" for t in tokens):
        lineas_sem = ["Sin palabras que analizar."]

    elif semantica_valida:
        lineas_sem = [
            "La consulta cumple las reglas semánticas."
        ]

    else:
        lineas_sem = [
            f"Error semántico {i}: {msg}"
            for i, msg in enumerate(errores_sem, start=1)
        ]

    lineas_sem += [
        f"Advertencia: {aviso}"
        for aviso in avisos_sem
    ]

    mostrar_en_caja(
        "semantico",
        semantica_valida,
        lineas_sem
    )

    resultado.delete("1.0", tk.END)

    resultado.insert(
        tk.END,
        f"Texto analizado: {texto_raw}\n"
        + "─" * 50 + "\n"
    )

    fallas = []

    if not lexico_ok:
        fallas.append("LÉXICO")

    if not sintaxis_valida:
        fallas.append("SINTÁCTICO")

    if not semantica_valida:
        fallas.append("SEMÁNTICO")

    if fallas:

        estado.config(
            text="ERROR: " + " + ".join(fallas),
            fg=ROJO
        )

        resultado.insert(
            tk.END,
            "❌ No se ejecutó el autómata: "
            "corrige los errores indicados.\n"
        )

        detener_animacion()
        dibujar_base()
        return

    texto = normalizar(texto_raw)

    recorrido = []
    error = None

    for letra in texto:

        if letra.isspace():
            continue

        if letra not in ALFABETO:
            error = letra
            break

        recorrido.append(letra)

    if recorrido:

        resultado.insert(
            tk.END,
            f"• Estado inicial: {recorrido[0]}\n"
        )

        resultado.insert(
            tk.END,
            "• Recorrido: "
            + " ➔ ".join(recorrido)
            + "\n"
        )

    if error:

        resultado.insert(
            tk.END,
            f"⛔ RECHAZADA: el símbolo '{error}' "
            f"no pertenece al alfabeto\n"
        )

        estado.config(
            text="TEXTO RECHAZADO",
            fg=ROJO
        )

    elif recorrido:

        resultado.insert(
            tk.END,
            f"✔ ACEPTADA (estado final: {recorrido[-1]})\n"
        )

        estado.config(
            text="TEXTO ACEPTADO",
            fg=VERDE
        )

    else:

        resultado.insert(
            tk.END,
            "⚠️ No hay letras para procesar.\n"
        )

        estado.config(
            text="SIN TEXTO",
            fg=GRIS
        )

    animar_recorrido(recorrido)


def limpiar():

    tabla.delete(*tabla.get_children())
    entrada.delete(0, tk.END)
    resultado.delete("1.0", tk.END)

    reiniciar_cajas()

    estado.config(
        text="● Esperando texto",
        fg=GRIS
    )

    detener_animacion()
    dibujar_base()


ventana = tk.Tk()

ventana.title(
    "Autómata de Búsqueda — Analizador Compilador"
)

ventana.geometry("1280x750")
ventana.configure(bg="#0F172A")

style = ttk.Style()
style.theme_use("clam")

style.configure(
    "Treeview",
    background="#1E293B",
    foreground="#F8FAFC",
    fieldbackground="#1E293B",
    rowheight=24,
    font=("Segoe UI", 9)
)

style.configure(
    "Treeview.Heading",
    background="#334155",
    foreground="#F8FAFC",
    font=("Segoe UI", 9, "bold")
)

style.map(
    "Treeview",
    background=[("selected", "#3B82F6")]
)


panel_der = tk.Frame(
    ventana,
    bg="#1E293B",
    bd=0
)

panel_der.pack(
    side="right",
    fill="both",
    padx=15,
    pady=15
)

lbl_canvas_titulo = tk.Label(
    panel_der,
    text="DIAGRAMA DE TRANSICIONES",
    font=("Segoe UI", 11, "bold"),
    bg="#1E293B",
    fg="#38BDF8"
)

lbl_canvas_titulo.pack(pady=(10, 5))

lienzo = tk.Canvas(
    panel_der,
    width=520,
    height=520,
    bg="#0F172A",
    relief="flat",
    bd=0,
    highlightthickness=1,
    highlightbackground="#334155"
)

lienzo.pack(padx=10, pady=5)

container_izq = tk.Frame(
    ventana,
    bg="#0F172A"
)

container_izq.pack(
    side="left",
    fill="both",
    expand=True,
    padx=(15, 0),
    pady=15
)

canvas_scroll = tk.Canvas(
    container_izq,
    bg="#0F172A",
    highlightthickness=0
)

scrollbar = ttk.Scrollbar(
    container_izq,
    orient="vertical",
    command=canvas_scroll.yview
)

panel_izq = tk.Frame(
    canvas_scroll,
    bg="#0F172A"
)

panel_izq.bind(
    "<Configure>",
    lambda e: canvas_scroll.configure(
        scrollregion=canvas_scroll.bbox("all")
    )
)

canvas_scroll.create_window(
    (0, 0),
    window=panel_izq,
    anchor="nw"
)

canvas_scroll.configure(
    yscrollcommand=scrollbar.set
)

canvas_scroll.pack(
    side="left",
    fill="both",
    expand=True
)

scrollbar.pack(
    side="right",
    fill="y"
)


def _on_mousewheel(event):
    canvas_scroll.yview_scroll(
        int(-1 * (event.delta / 120)),
        "units"
    )


canvas_scroll.bind_all(
    "<MouseWheel>",
    _on_mousewheel
)

header_frame = tk.Frame(
    panel_izq,
    bg="#0F172A"
)

header_frame.pack(
    fill="x",
    pady=(0, 5)
)

tk.Label(
    header_frame,
    text="⚡ AUTÓMATA DE BÚSQUEDA",
    font=("Segoe UI", 16, "bold"),
    bg="#0F172A",
    fg="#F8FAFC"
).pack(anchor="w")

tk.Label(
    header_frame,
    text="Panel de control y análisis",
    font=("Segoe UI", 9),
    bg="#0F172A",
    fg="#64748B"
).pack(anchor="w")


input_frame = tk.Frame(
    panel_izq,
    bg="#1E293B",
    padx=12,
    pady=10,
    highlightthickness=1,
    highlightbackground="#334155"
)

input_frame.pack(
    fill="x",
    pady=6
)

tk.Label(
    input_frame,
    text="Ingrese la consulta o texto a analizar:",
    font=("Segoe UI", 9, "bold"),
    bg="#1E293B",
    fg="#CBD5E1"
).pack(
    anchor="w",
    pady=(0, 4)
)

entry_container = tk.Frame(
    input_frame,
    bg="#1E293B"
)

entry_container.pack(fill="x")

entrada = tk.Entry(
    entry_container,
    font=("Segoe UI", 11),
    bg="#0F172A",
    fg="#F8FAFC",
    insertbackground="white",
    relief="flat",
    highlightthickness=1,
    highlightbackground="#475569",
    highlightcolor="#3B82F6"
)

entrada.pack(
    side="left",
    fill="x",
    expand=True,
    ipady=4,
    ipadx=4
)

entrada.bind(
    "<Return>",
    lambda event: procesar()
)

btn_procesar = tk.Button(
    entry_container,
    text="Procesar",
    command=procesar,
    bg="#2563EB",
    fg="white",
    font=("Segoe UI", 9, "bold"),
    relief="flat",
    activebackground="#1D4ED8",
    activeforeground="white",
    padx=12,
    cursor="hand2"
)

btn_procesar.pack(
    side="left",
    padx=(6, 0)
)

btn_limpiar = tk.Button(
    entry_container,
    text="Limpiar",
    command=limpiar,
    bg="#334155",
    fg="#F8FAFC",
    font=("Segoe UI", 9),
    relief="flat",
    activebackground="#475569",
    activeforeground="white",
    padx=10,
    cursor="hand2"
)

btn_limpiar.pack(
    side="left",
    padx=(4, 0)
)

estado_frame = tk.Frame(
    panel_izq,
    bg="#0F172A"
)

estado_frame.pack(
    fill="x",
    pady=4
)

estado = tk.Label(
    estado_frame,
    text="● Esperando texto",
    font=("Segoe UI", 10, "bold"),
    bg="#0F172A",
    fg=GRIS
)

estado.pack(anchor="w")

token_frame = tk.Frame(
    panel_izq,
    bg="#1E293B",
    padx=10,
    pady=8,
    highlightthickness=1,
    highlightbackground="#334155"
)

token_frame.pack(
    fill="x",
    pady=4
)

tk.Label(
    token_frame,
    text="Analizador Léxico (Tokens)",
    font=("Segoe UI", 9, "bold"),
    bg="#1E293B",
    fg="#CBD5E1"
).pack(
    anchor="w",
    pady=(0, 2)
)

tabla = ttk.Treeview(
    token_frame,
    columns=("lexema", "tipo", "posicion"),
    show="headings",
    height=4
)

tabla.heading("lexema", text="Lexema")
tabla.heading("tipo", text="Token")
tabla.heading("posicion", text="Posición")

tabla.column("lexema", width=160, anchor="center")
tabla.column("tipo", width=100, anchor="center")
tabla.column("posicion", width=60, anchor="center")

tabla.tag_configure(
    "PALABRA",
    foreground="#34D399"
)

tabla.tag_configure(
    "ESPACIO",
    foreground="#94A3B8"
)

tabla.tag_configure(
    "ERROR",
    foreground="#F87171"
)

tabla.pack(
    fill="x",
    pady=2
)

fila_cajas = tk.Frame(
    panel_izq,
    bg="#0F172A"
)

fila_cajas.pack(
    fill="x",
    pady=6
)

fila_cajas.columnconfigure(0, weight=1)
fila_cajas.columnconfigure(1, weight=1)

analizadores_info = [
    ("lexico", "Léxico", 0, 0),
    ("sintactico", "Sintáctico", 0, 1),
    ("semantico", "Semántico", 1, 0)
]

for clave, nombre, r, c in analizadores_info:

    columna = tk.Frame(
        fila_cajas,
        bg="#1E293B",
        padx=8,
        pady=6,
        highlightthickness=1,
        highlightbackground="#334155"
    )

    columna.grid(
        row=r,
        column=c,
        sticky="nsew",
        padx=3,
        pady=3
    )

    titulo = tk.Label(
        columna,
        text=f"•  {nombre}",
        font=("Segoe UI", 9, "bold"),
        bg="#1E293B",
        fg=GRIS
    )

    titulo.pack(
        anchor="w",
        pady=(0, 2)
    )

    caja = tk.Text(
        columna,
        height=3,
        width=20,
        font=("Consolas", 8),
        bg="#0F172A",
        fg="#F8FAFC",
        relief="flat",
        highlightthickness=1,
        highlightbackground="#334155",
        highlightcolor="#3B82F6",
        padx=4,
        pady=4,
        wrap="word"
    )

    caja.pack(
        fill="both",
        expand=True
    )

    CAJAS[clave] = (caja, titulo, nombre)



res_frame = tk.Frame(
    panel_izq,
    bg="#1E293B",
    padx=10,
    pady=8,
    highlightthickness=1,
    highlightbackground="#334155"
)

res_frame.pack(
    fill="x",
    pady=6
)

tk.Label(
    res_frame,
    text="Resultado y Recorrido de Transiciones",
    font=("Segoe UI", 9, "bold"),
    bg="#1E293B",
    fg="#CBD5E1"
).pack(
    anchor="w",
    pady=(0, 2)
)

resultado = tk.Text(
    res_frame,
    height=4,
    font=("Consolas", 9),
    bg="#0F172A",
    fg="#38BDF8",
    relief="flat",
    highlightthickness=1,
    highlightbackground="#334155",
    padx=6,
    pady=6,
    wrap="word"
)

resultado.pack(
    fill="both",
    expand=True
)



dibujar_base()
ventana.mainloop()
