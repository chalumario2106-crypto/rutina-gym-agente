"""
API que conecta Bubble con el agente de LangGraph.

Bubble (con su conector de API) llama a POST /evaluar-sesion
mandando el reporte del usuario + su perfil + su historial,
y recibe de vuelta el feedback ya armado.
"""

from fastapi import FastAPI
from pydantic import BaseModel
from typing import List

from graph import app_graph, PerfilUsuario, SesionPrevia

app = FastAPI(title="Rutina Gym - Agente de Evaluación")


class EvaluarSesionRequest(BaseModel):
    reporte_texto: str
    perfil: PerfilUsuario
    historial: List[SesionPrevia] = []


class EvaluarSesionResponse(BaseModel):
    respuesta_final: str
    detalle: dict


@app.post("/evaluar-sesion", response_model=EvaluarSesionResponse)
async def evaluar_sesion(req: EvaluarSesionRequest):
    estado_inicial = {
        "reporte_texto": req.reporte_texto,
        "perfil": req.perfil,
        "historial": req.historial,
        "reporte_estructurado": {},
        "evaluacion": {},
        "respuesta_final": "",
    }

    resultado = app_graph.invoke(estado_inicial)

    return EvaluarSesionResponse(
        respuesta_final=resultado["respuesta_final"],
        detalle=resultado["evaluacion"],
    )


@app.get("/")
async def health_check():
    return {"status": "ok", "mensaje": "Agente de Rutina Gym activo"}
