"""DiceNet: MobileNetV2 backbone with per-die-type value heads.

type_head        → 7 classes  (d4, d6, d8, d10, d12, d20, none)
value_heads[die] → N classes  (N = number of faces on that die, 1-indexed → 0-indexed)

The "none" class has no value head.  During training, value loss is masked so
that "none" samples never contribute to the value heads.  During inference,
a "none" prediction suppresses the bounding-box label entirely.
"""
import torch
import torch.nn as nn
from torchvision.models import mobilenet_v2, MobileNet_V2_Weights

# "none" must be last so existing model checkpoints can be extended by simply
# replacing the type_head linear layer.
DICE_TYPES = ["d4", "d6", "d8", "d10", "d12", "d20", "none"]
NONE_IDX   = DICE_TYPES.index("none")

# Number of faces per die type — also the size of each per-type value head
DICE_FACES = {"d4": 4, "d6": 6, "d8": 8, "d10": 10, "d12": 12, "d20": 20}


class DiceNet(nn.Module):
    def __init__(self, pretrained: bool = True):
        super().__init__()
        weights = MobileNet_V2_Weights.DEFAULT if pretrained else None
        backbone = mobilenet_v2(weights=weights)
        self.features = backbone.features          # output: (B, 1280, H/32, W/32)
        self.pool = nn.AdaptiveAvgPool2d(1)        # → (B, 1280, 1, 1)
        feat_dim = 1280

        self.type_head = nn.Linear(feat_dim, len(DICE_TYPES))

        # One value head per die type — avoids cross-die confusion in the value signal
        self.value_heads = nn.ModuleDict({
            die: nn.Linear(feat_dim, faces)
            for die, faces in DICE_FACES.items()
        })

    def forward(self, x: torch.Tensor):
        """Returns (type_logits, value_logits_dict).

        type_logits        : (B, 6)
        value_logits_dict  : {die_name: (B, N_faces)}
        """
        x = self.features(x)
        x = self.pool(x).flatten(1)
        type_logits = self.type_head(x)
        value_logits = {die: head(x) for die, head in self.value_heads.items()}
        return type_logits, value_logits


def load_model(path: str, device: str = None) -> DiceNet:
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    model = DiceNet(pretrained=False)
    model.load_state_dict(torch.load(path, map_location=device))
    model.eval().to(device)
    return model
