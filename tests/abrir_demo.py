"""Inicia o programa de verdade e confere se ele responde. Usado nos testes automáticos."""
import json
import os
import subprocess
import sys
import time
import urllib.request

ambiente = {**os.environ, "PORTA": "5099"}
p = subprocess.Popen([sys.executable, "-m", "consulta_aberta", "--demo", "--sem-navegador"],
                     env=ambiente)
try:
    for _ in range(60):
        time.sleep(1)
        if p.poll() is not None:
            sys.exit("O programa fechou sozinho.")
        try:
            with urllib.request.urlopen("http://127.0.0.1:5099/api/config", timeout=2) as r:
                config = json.load(r)
            break
        except OSError:
            continue
    else:
        sys.exit("O programa não respondeu em 60 segundos.")
    assert config["demo"] and config["assinatura"]
    print("Programa respondeu.")
finally:
    p.terminate()
