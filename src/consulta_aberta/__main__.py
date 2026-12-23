"""Ponto de partida: consulta-aberta [--demo] [--sem-navegador]"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import webbrowser

from dotenv import find_dotenv, load_dotenv
from werkzeug.serving import make_server

from .app import criar_app
from .config import Config


def main() -> None:
    p = argparse.ArgumentParser(prog="consulta-aberta")
    p.add_argument("--demo", action="store_true",
                   help="dados fictícios, sem IA e com assinatura simulada")
    p.add_argument("--sem-navegador", action="store_true")
    args = p.parse_args()

    load_dotenv(find_dotenv(usecwd=True))
    # O registro de acessos do servidor incluiria os códigos de autorização.
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    try:
        forcar = {}
        if args.demo:
            from icp_nuvem.simulador import criar_app as criar_simulador
            simulador = make_server("127.0.0.1", 0, criar_simulador(), threaded=True)
            threading.Thread(target=simulador.serve_forever, daemon=True).start()
            forcar = dict(demo=True, transcricao="local", psc_client_id="demo",
                          psc_client_secret="demo", psc_redirect="", psc_prefixo="/v0/oauth",
                          psc_codificacao_hash="base64",
                          psc_base=f"http://127.0.0.1:{simulador.server_port}")
        cfg = Config.do_ambiente(**forcar)
        servidor = make_server("127.0.0.1", cfg.porta, criar_app(cfg), threaded=True)
    except (ValueError, OSError) as exc:
        sys.exit(f"Não foi possível iniciar: {exc}")

    endereco = f"http://127.0.0.1:{cfg.porta}"
    print(f"Consulta Aberta em {endereco}")
    print(f"  Áudio: {cfg.destino_audio}")
    print(f"  Redação: {cfg.destino_texto}")
    print("  Para encerrar e apagar tudo da memória: Ctrl+C")
    if not args.sem_navegador:
        threading.Timer(0.6, webbrowser.open, [endereco]).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
