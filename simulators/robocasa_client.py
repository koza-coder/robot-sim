# robocasa_client.py (Claude 2026-12-26): starts vla.cpp's RoboCasa client with our ready-made vla_pb2.py, so protoc is not needed. Arguments: the client's own.
import runpy, sys
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R / 'robocasa-sim' / 'eval'), str(R / 'setup')]
import vla_pb2  # noqa: F401  the client uses it when it is loaded already
C = R / 'robocasa-sim' / 'eval' / 'client' / 'run_robocasa_client_direct.py'
sys.argv[0] = str(C)
runpy.run_path(str(C), run_name='__main__')
