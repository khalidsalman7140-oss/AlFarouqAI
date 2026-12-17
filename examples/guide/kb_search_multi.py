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

ai.run('kb.index', text='الإجازة السنوية ثلاثون يوما', source='hr', store=OUT/'a.json')
ai.run('kb.index', text='الإجازة المرضية بتقرير طبي', source='med', store=OUT/'b.json')
result = ai.run('kb.search_multi', query='الإجازة', stores=[OUT/'a.json', OUT/'b.json'], k=2)
print(result.to_dict())
