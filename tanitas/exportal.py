"""A tanított háló átalakítása a szervernek. python exportal.py háló.pt háló.onnx [mely]   (mely: a csillagleszedő)"""
import sys

import torch

from halo import Deep, Net, export

d = torch.load(sys.argv[1], map_location="cpu")
deep = len(sys.argv) > 3
net = Deep(tuple(d["c"])) if deep else Net(tuple(d["c"]), 1)
net.load_state_dict(d["net"])
export(net, sys.argv[2], 3 if deep else 1)
