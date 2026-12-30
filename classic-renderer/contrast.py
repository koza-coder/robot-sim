# contrast.py (Claude 2026-12-30): ContrastFlow (arXiv 2612.27445) on / off. The model plans every movement a second time without the picture parts the
# instruction looks at and strengthens the difference. The value goes with every request, so a click counts from the next model answer on.
import os
MODELS = ('pi05',)      # the server has it for these
STRENGTH = 2.0          # the paper's value
state = {'on': os.environ.get('ROBOT_SIM_CONTRAST') == '1'}


def install():
    from client.vla_cpp_client import VlaCppClient
    before = VlaCppClient._maybe_add_fixed_noise

    def add(self, req):
        if self.arch in MODELS and 'contrast' in req.DESCRIPTOR.fields_by_name:
            req.contrast = STRENGTH if state['on'] else 0.0
        return before(self, req)
    VlaCppClient._maybe_add_fixed_noise = add


def switch():
    state['on'] = not state['on']
    print('ContrastFlow: %s from the next model answer on' % ('ON' if state['on'] else 'off'), flush=True)
    return state['on']
