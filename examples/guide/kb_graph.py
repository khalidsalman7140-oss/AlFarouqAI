from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from pathlib import Path
import tempfile, threading
from alfarouqai import AI, Client, Config, Scheduler, prepare_model
from examples.guide_support import make_fixtures, media_fixtures, model_server, broker, modbus_server, create_onnx
ROOT = Path.cwd()  # run from the unpacked AlFarouqAI directory
PHOTO = ROOT/'identity/founder/khalid-salman-original.jpg'
workspace = tempfile.TemporaryDirectory()
DATA, OUT = make_fixtures(workspace.name)
ai = Client()

ai.run('kb.index', text='ibn sina wrote the canon of medicine', source='c1', store=OUT/'g.json')
ai.run('kb.index', text='the canon of medicine was taught in europe', source='c2', store=OUT/'g.json')
result = ai.run('kb.graph', query='sina', store=OUT/'g.json', k=2)
print(result.to_dict())
