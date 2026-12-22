"""
Agente de evaluación de rutinas para "Rutina Gym".

Flujo del grafo:
1. parse_report     -> Extrae datos estructurados del reporte hablado/escrito del usuario
                       (qué ejercicio hizo, peso, series, repeticiones, sensaciones).
2. build_context    -> Arma el contexto completo: perfil del usuario + historial de progreso.
3. evaluate_session -> El LLM compara lo reportado contra el perfil/historial y genera:
                       - qué estuvo bien
                       - qué le faltó
                       - cómo puede mejorar
4. format_response  -> Deja la respuesta lista para mostrar/leer en voz alta en la app.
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
        model="gemini-3.8-flash",
        temperature=0.3,
        google_api_key=os.getenv("GOOGLE_API_KEY"),
    )


def extraer_texto(response) -> str:
    """Algunos modelos devuelven response.content como texto simple,
    otros como una lista de partes. Esta función normaliza ambos casos."""
    contenido = response.content
    if isinstance(contenido, str):
        return contenido.strip()
    if isinstance(contenido, list):
        partes = []
        for parte in contenido:
            if isinstance(parte, str):
                partes.append(parte)
            elif isinstance(parte, dict):
                partes.append(parte.get("text", ""))
        return "".join(partes).strip()
    return str(contenido).strip()


# ---------------------------------------------------------------------------
# 3. Nodos
# ---------------------------------------------------------------------------

def parse_report(state: EstadoAgente) -> EstadoAgente:
    """Convierte el texto libre del usuario en datos estructurados."""
    llm = get_llm()

    prompt = f"""Extrae la información de este reporte de entrenamiento y devuélvela
SOLO en formato JSON válido, sin texto adicional, con esta forma exacta:

{{
  "ejercicio": "nombre del ejercicio",
  "peso_kg": numero,
  "series": numero,
  "repeticiones": numero,
  "sensaciones": "lo que el usuario dijo sobre cómo se sintió (si lo mencionó, si no, string vacío)"
}}

Reporte del usuario:
"{state['reporte_texto']}"
"""
    response = llm.invoke(prompt)
    texto = extraer_texto(response)

    # Limpieza por si el modelo agrega ```json ... ```
    texto = texto.replace("```json", "").replace("```", "").strip()

    try:
        datos = json.loads(texto)
    except json.JSONDecodeError:
        datos = {
            "ejercicio": "desconocido",
            "peso_kg": 0,
            "series": 0,
            "repeticiones": 0,
            "sensaciones": "",
        }

    state["reporte_estructurado"] = datos
    return state


def build_context(state: EstadoAgente) -> EstadoAgente:
    """No llama al LLM: solo organiza perfil + historial para el siguiente nodo.
    En producción, aquí es donde Bubble ya te habrá mandado perfil e historial
    reales (no hay que hacer nada más, ya vienen en el estado inicial)."""
    return state


def evaluate_session(state: EstadoAgente) -> EstadoAgente:
    """Nodo principal: compara el reporte contra el perfil y el historial,
    y genera el feedback (bien / faltó / cómo mejorar)."""
    llm = get_llm()
    perfil = state["perfil"]
    historial = state["historial"]
    reporte = state["reporte_estructurado"]

    historial_texto = "\n".join(
        f"- {h['fecha']}: {h['ejercicio']} — {h['peso_kg']}kg x {h['series']}x{h['repeticiones']}"
        for h in historial
    ) or "Sin sesiones previas registradas."

    prompt = f"""Eres un entrenador personal experto y empático. Evalúa la sesión de
entrenamiento que acaba de reportar el usuario, usando su perfil y su historial.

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

SESIÓN QUE ACABA DE REPORTAR:
- Ejercicio: {reporte['ejercicio']}
- Peso usado: {reporte['peso_kg']} kg
- Series: {reporte['series']}
- Repeticiones: {reporte['repeticiones']}
- Cómo se sintió: {reporte.get('sensaciones') or 'no lo mencionó'}

Responde SOLO en este formato JSON, sin texto adicional:

{{
  "que_estuvo_bien": "1-2 frases concretas y motivadoras",
  "que_le_falto": "1-2 frases concretas, honestas, sin ser duro",
  "como_mejorar": "1-2 frases con una recomendación accionable para la próxima sesión",
  "alerta_salud": "string vacío, o un aviso breve SOLO si el peso/series parecen
                   riesgosos dadas sus restricciones médicas o nivel"
}}
"""
    response = llm.invoke(prompt)
    texto = extraer_texto(response).replace("```json", "").replace("```", "").strip()

    try:
        evaluacion = json.loads(texto)
    except json.JSONDecodeError:
        evaluacion = {
            "que_estuvo_bien": "Completaste tu sesión, ¡eso ya es un logro!",
            "que_le_falto": "No pude analizar el detalle completo esta vez.",
            "como_mejorar": "Intenta reportar de nuevo con más detalle.",
            "alerta_salud": "",
        }

    state["evaluacion"] = evaluacion
    return state


def format_response(state: EstadoAgente) -> EstadoAgente:
    """Arma el texto final, listo para mostrar en pantalla o leer en voz alta."""
    ev = state["evaluacion"]

    partes = [
        f"✅ Lo que hiciste bien: {ev['que_estuvo_bien']}",
        f"⚠️ Lo que te faltó: {ev['que_le_falto']}",
        f"💡 Cómo mejorar: {ev['como_mejorar']}",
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

    graph.add_node("parse_report", parse_report)
    graph.add_node("build_context", build_context)
    graph.add_node("evaluate_session", evaluate_session)
    graph.add_node("format_response", format_response)

    graph.set_entry_point("parse_report")
    graph.add_edge("parse_report", "build_context")
    graph.add_edge("build_context", "evaluate_session")
    graph.add_edge("evaluate_session", "format_response")
    graph.add_edge("format_response", END)

    return graph.compile()


# Instancia compilada, lista para usar desde main.py
app_graph = build_graph()
