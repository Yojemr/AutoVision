"""Errores HTTP con formato uniforme: {"detail": {"code": "...", "message": "..."}}"""
from fastapi import HTTPException


def error(status: int, code: str, message: str, headers: dict | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message}, headers=headers)
