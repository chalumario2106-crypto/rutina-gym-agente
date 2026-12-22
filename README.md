# Agente de Evaluación — Rutina Gym

Este backend recibe el reporte hablado/escrito de una sesión de gym, lo compara
contra el perfil y el historial del usuario, y devuelve feedback: qué estuvo
bien, qué faltó y cómo mejorar.

Usa **LangGraph** (el flujo de razonamiento) + **Gemini** (el modelo que
entiende y genera el feedback).

---

## 1. Qué hace cada archivo

- `graph.py` → el "cerebro": los nodos y la lógica de evaluación.
- `main.py` → la API (FastAPI) que Bubble va a llamar.
- `requirements.txt` → las librerías necesarias.
- `.env.example` → plantilla para tu clave de Gemini.

---

## 2. Probarlo en tu computadora (opcional, antes de subirlo)

```bash
# 1. Crear entorno virtual
python -m venv venv
source venv/bin/activate   # En Windows: venv\Scripts\activate

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Configurar tu clave de Gemini
cp .env.example .env
# Abre .env y pega tu clave real de Google AI Studio (aistudio.google.com)

# 4. Correrlo localmente
uvicorn main:app --reload --port 8000
```

Luego abre `http://localhost:8000/docs` en tu navegador: ahí puedes probar el
endpoint `/evaluar-sesion` directamente, sin necesidad de Bubble todavía.

---

## 3. Subirlo a internet (para que Bubble pueda llamarlo)

La forma más simple y gratuita para empezar: **Render.com**

1. Crea una cuenta en https://render.com
2. Sube este proyecto a un repositorio de GitHub (puede ser privado).
3. En Render: "New +" → "Web Service" → conecta tu repo.
4. Configura:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `uvicorn main:app --host 0.0.0.0 --port 10000`
5. En la sección "Environment", agrega la variable:
   - `GOOGLE_API_KEY` = tu clave real de Gemini
6. Al terminar el despliegue, Render te da una URL como:
   `https://rutina-gym-agente.onrender.com`

Esa URL es la que vas a usar en Bubble.

---

## 4. Conectarlo con Bubble

En Bubble, usa el plugin **"API Connector"** (gratuito, viene instalado):

1. Agrega una nueva API, nómbrala "Agente Rutina Gym".
2. Crea un llamado (call):
   - **Método:** POST
   - **URL:** `https://TU-URL-DE-RENDER.onrender.com/evaluar-sesion`
   - **Body type:** JSON
   - **Body de ejemplo** (Bubble detecta los campos automáticamente):

```json
{
  "reporte_texto": "Hice sentadillas con 40 kilos, 3 series de 10, me costó un poco la última serie",
  "perfil": {
    "nombre": "Mario",
    "edad": 45,
    "peso_kg": 75,
    "estatura_cm": 168,
    "objetivo": "Perder peso",
    "nivel_experiencia": "Principiante",
    "restricciones_medicas": "ninguno"
  },
  "historial": [
    {
      "fecha": "2026-12-15",
      "ejercicio": "Sentadillas",
      "peso_kg": 35,
      "series": 3,
      "repeticiones": 10
    }
  ]
}
```

3. En el flujo de tu app (workflow), cuando el usuario termine de reportar su
   sesión (por voz o texto), llama a esta API pasando:
   - El texto ya transcrito (`reporte_texto`)
   - Los campos del perfil del usuario (ya los tienes guardados en Bubble)
   - Su historial de progreso (de la pantalla "Progreso" que ya armaste)

4. Muestra `respuesta_final` en pantalla, y si quieres que se lea en voz alta,
   usa un plugin de "Text to Speech" de Bubble (hay varios gratuitos en el
   marketplace) pasándole ese mismo texto.

---

## 5. Sobre el comando de voz (lo que falta decidir)

Este backend recibe **texto**, no audio. Para convertir la voz del usuario a
texto antes de llamar a esta API, la opción más simple y gratuita es:

- **Web Speech API** del navegador (funciona en Chrome/Edge): Bubble tiene
  plugins gratuitos en el marketplace que ya la integran
  (busca "Speech to Text" en el marketplace de Bubble).

Esa transcripción es el texto que mandas como `reporte_texto` en el paso 4.

---

## 6. Siguientes pasos sugeridos

- Empieza probando el endpoint manualmente (paso 2) antes de conectar Bubble.
- Primero con texto escrito; agrega voz a texto después, una vez que el
  feedback del agente ya funcione bien.
- Si quieres, el siguiente paso natural es agregar memoria/persistencia real
  (que el agente recuerde conversaciones, no solo el historial que le mandas
  cada vez) — eso se puede agregar después sin rehacer nada de lo ya hecho.
