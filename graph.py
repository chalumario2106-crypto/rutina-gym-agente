"""
Agente de evaluación de rutinas para "Rutina Gym".

Flujo del grafo (optimizado para gastar la mitad de cuota de Gemini):
1. parse_and_evaluate -> EN UNA SOLA llamada a Gemini: extrae los datos del
                         reporte del usuario (ejercicio, peso, series, reps,
                         sensaciones) Y genera la evaluación completa
                         (qué estuvo bien, qué le faltó, cómo mejorar, alerta
                         de salud), usando también el perfil y el historial.
2. format_response    -> Deja la respuesta lista para mostrar/leer en voz alta.

NOTA (cambio respecto a la versión anterior): antes esto eran 2 nodos
("parse_report" y "evaluate_session"), cada uno con su propia llamada a
Gemini, es decir, 2 llamadas por cada reporte. El límite gratuito diario de
Gemini es de 20 llamadas/día, así que solo alcanzaba para 10 reportes al día
en total. Esta versión combina ambos pasos en un solo prompt y una sola
llamada, así que el mismo límite ahora alcanza para 20 reportes al día.
Sigue usando Gemini (gemini-2.0-flash); no se cambió de proveedor.
"""

import os
import json
from typing import TypedDict, List, Optional

from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# 1. Definición del estado (lo que viaja entre nodos)
# ---------------------------------------------------------------------------

class SesionPrevia(TypedDict):
    fecha: str
    ejercicio: str
    peso_kg: float
    series: int
    repeticiones: int


class PerfilUsuario(TypedDict):
    nombre: str
    edad: int
    peso_kg: float
    estatura_cm: float
    objetivo: str              # ej: "Perder peso", "Ganar músculo"
    nivel_experiencia: str      # ej: "Principiante", "Intermedio", "Avanzado"
    restricciones_medicas: str


class EstadoAgente(TypedDict):
    # Entrada cruda (texto ya convertido de voz, o escrito directamente)
    reporte_texto: str

    # Datos del usuario (vienen de Bubble vía la API)
    perfil: PerfilUsuario
    historial: List[SesionPrevia]

    # Lo que se va llenando durante el flujo
    reporte_estructurado: dict
    evaluacion: dict
    respuesta_final: str


# ---------------------------------------------------------------------------
# 2. LLM (Gemini)
# ---------------------------------------------------------------------------

def get_llm():
    return ChatGoogleGenerativeAI(
        model="gemini-2.0-flash",
        temperature=0.3,
        google_api_key=os.getenv("GOOGLE_API_KEY"),
    )


# ---------------------------------------------------------------------------
# 3. Nodos
# ---------------------------------------------------------------------------

def parse_and_evaluate(state: EstadoAgente) -> EstadoAgente:
    """UNA sola llamada a Gemini que extrae el reporte Y evalúa la sesión,
    usando el perfil y el historial del usuario."""
    llm = get_llm()
    perfil = state["perfil"]
    historial = state["historial"]

    historial_texto = "\n".join(
        f"- {h['fecha']}: {h['ejercicio']} — {h['peso_kg']}kg x {h['series']}x{h['repeticiones']}"
        for h in historial
    ) or "Sin sesiones previas registradas."

    prompt = f"""Eres un entrenador personal experto y empático.

PASO 1: Extrae del siguiente reporte de entrenamiento (texto libre del
usuario) el ejercicio, peso usado, series, repeticiones y cómo se sintió.

PASO 2: Con esos datos ya extraídos, evalúa la sesión usando el perfil y el
historial del usuario que se dan abajo.

PERFIL DEL USUARIO:
- Nombre: {perfil['nombre']}
- Edad: {perfil['edad']}
- Peso: {perfil['peso_kg']} kg
- Estatura: {perfil['estatura_cm']} cm
- Objetivo: {perfil['objetivo']}
- Nivel de experiencia: {perfil['nivel_experiencia']}
- Restricciones médicas: {perfil['restricciones_medicas']}

HISTORIAL DE SESIONES PREVIAS (mismo ejercicio u otros):
{historial_texto}

REPORTE QUE ACABA DE ESCRIBIR EL USUARIO:
"{state['reporte_texto']}"

Responde SOLO en este formato JSON, sin texto adicional, con esta forma
exacta (incluye ambas partes, "reporte" y "evaluacion"):

{{
  "reporte": {{
    "ejercicio": "nombre del ejercicio",
    "peso_kg": numero,
    "series": numero,
    "repeticiones": numero,
    "sensaciones": "lo que el usuario dijo sobre cómo se sintió (si lo mencionó, si no, string vacío)"
  }},
  "evaluacion": {{
    "que_estuvo_bien": "1-2 frases concretas y motivadoras",
    "que_le_falto": "1-2 frases concretas, honestas, sin ser duro",
    "como_mejorar": "1-2 frases con una recomendación accionable para la próxima sesión",
    "alerta_salud": "string vacío, o un aviso breve SOLO si el peso/series parecen riesgosos dadas sus restricciones médicas o nivel"
  }}
}}
"""
    response = llm.invoke(prompt)
    texto = response.content.strip().replace("```json", "").replace("```", "").strip()

    try:
        datos = json.loads(texto)
        reporte = datos.get("reporte", {})
        evaluacion = datos.get("evaluacion", {})
    except json.JSONDecodeError:
        reporte = {
            "ejercicio": "desconocido",
            "peso_kg": 0,
            "series": 0,
            "repeticiones": 0,
            "sensaciones": "",
        }
        evaluacion = {
            "que_estuvo_bien": "Completaste tu sesión, ¡eso ya es un logro!",
            "que_le_falto": "No pude analizar el detalle completo esta vez.",
            "como_mejorar": "Intenta reportar de nuevo con más detalle.",
            "alerta_salud": "",
        }

    state["reporte_estructurado"] = reporte
    state["evaluacion"] = evaluacion
    return state


def format_response(state: EstadoAgente) -> EstadoAgente:
    """Arma el texto final, listo para mostrar en pantalla o leer en voz alta."""
    ev = state["evaluacion"]

    partes = [
        f"✅ Lo que hiciste bien: {ev.get('que_estuvo_bien', '')}",
        f"⚠️ Lo que te faltó: {ev.get('que_le_falto', '')}",
        f"💡 Cómo mejorar: {ev.get('como_mejorar', '')}",
    ]
    if ev.get("alerta_salud"):
        partes.append(f"🩺 Importante: {ev['alerta_salud']}")

    state["respuesta_final"] = "\n".join(partes)
    return state


# ---------------------------------------------------------------------------
# 4. Construcción del grafo
# ---------------------------------------------------------------------------

def build_graph():
    graph = StateGraph(EstadoAgente)

    graph.add_node("parse_and_evaluate", parse_and_evaluate)
    graph.add_node("format_response", format_response)

    graph.set_entry_point("parse_and_evaluate")
    graph.add_edge("parse_and_evaluate", "format_response")
    graph.add_edge("format_response", END)

    return graph.compile()


# Instancia compilada, lista para usar desde main.py
app_graph = build_graph()
