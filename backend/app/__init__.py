# DocuMind Backend
import os

# LiteLLM fetches its price list from GitHub when imported unless this is set beforehand.
if os.environ.get("DOCUMIND_MODE") == "private":
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
