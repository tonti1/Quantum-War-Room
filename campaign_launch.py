"""Lanzamiento Windows de campañas, desacoplado de Streamlit para pruebas.

La GUI nunca escribe EN_COLA después de iniciar el subproceso: esa carrera
sobrescribía INVESTIGANDO y hacía parecer que el supervisor no arrancó.
"""
from __future__ import annotations
import subprocess
import sys
import time
from core import BASE, connect


def launch_campaign(cid):
    logs=BASE/'logs';logs.mkdir(exist_ok=True)
    handle=(logs/f'{cid}.log').open('ab',buffering=0)
    try:
        p=subprocess.Popen([sys.executable,str(BASE/'autonomous_campaign.py'),cid],
                           cwd=str(BASE),stdout=handle,stderr=subprocess.STDOUT,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    finally:
        handle.close()
    # Only the child that acquired the OS lock owns the persisted PID.
    # A duplicate launch must not replace the legitimate supervisor's identity.
    return p.pid
