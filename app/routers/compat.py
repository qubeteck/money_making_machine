r"""OpenAI-style discovery endpoint.

A few tools probe ``/v1/models`` before using an HTTP API. Money Machine is
a trading bot rather than an LLM server, so the list contains the strategy
engine itself. This keeps discovery clients from treating the whole app as
unavailable while still making the non-LLM nature explicit in the docs.

.. warning::
   Clients using this endpoint as a generic LLM model discovery service will
   be disappointed — the returned "models" are trading strategy identifiers,
   not machine-learning models.  The ``id`` value (``"money-machine-smc-v1"``)
   is an internal strategy ID, not a model name.

   This endpoint is intentionally limited and **must not** be exposed as a
   general-purpose OpenAI-compatible API.  doing so may lead third-party
   clients to attempt trading operations on model artifacts that do not exist.

.. versionchanged:: 2026.11
   Added explicit warning to discourage misuse of this endpoint as an LLM
   model discovery service.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas import OpenAIModel, OpenAIModelList

router = APIRouter(tags=["compatibility"])

MODEL_ID = "money-machine-smc-v1"


@router.get("/v1/models", response_model=OpenAIModelList)
async def list_models() -> OpenAIModelList:
    """OpenAI-style discovery endpoint.

    A few tools probe ``/v1/models`` before using an HTTP API. Money Machine is
    a trading bot rather than an LLM server, so the list contains the strategy
    engine itself. This keeps discovery clients from treating the whole app as
    unavailable while still making the non-LLM nature explicit in the docs.

    .. warning::
       Clients using this endpoint as a generic LLM model discovery service will
       be disappointed — the returned "models" are trading strategy identifiers,
       not machine-learning models.  The ``id`` value (``"money-machine-smc-v1"``)
       is an internal strategy ID, not a model name.

       This endpoint is intentionally limited and **must not** be exposed as a
       general-purpose OpenAI-compatible API.  doing so may lead third-party
       clients to attempt trading operations on model artifacts that do not exist.

    .. versionchanged:: 2026.11
       Added explicit warning to discourage misuse of this endpoint as an LLM
       model discovery service.
    """
    return OpenAIModelList(
        data=[
            OpenAIModel(
                id=MODEL_ID,
                owned_by="money-machine",
            )
        ]
    )