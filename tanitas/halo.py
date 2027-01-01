"""Kis U-háló: a képből a zajt (vagy az élesítés javítását) becsli meg, ezt kell a képhez adni."""
import torch
import torch.nn as nn


def block(a, b):
    return nn.Sequential(nn.Conv2d(a, b, 3, padding=1), nn.ReLU(inplace=True), nn.Conv2d(b, b, 3, padding=1), nn.ReLU(inplace=True))


class Net(nn.Module):
    def __init__(self, c=(24, 40, 64, 64), ch=3):
        super().__init__()
        self.e0, self.e1, self.e2, self.e3 = block(ch, c[0]), block(c[0], c[1]), block(c[1], c[2]), block(c[2], c[3])
        self.down = nn.MaxPool2d(2)
        self.u2, self.u1, self.u0 = (nn.ConvTranspose2d(a, b, 2, stride=2) for a, b in ((c[3], c[2]), (c[2], c[1]), (c[1], c[0])))
        self.d2, self.d1, self.d0 = block(c[2] * 2, c[2]), block(c[1] * 2, c[1]), block(c[0] * 2, c[0])
        self.out = nn.Conv2d(c[0], ch, 3, padding=1)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)

    def forward(self, x):
        a = self.e0(x)
        b = self.e1(self.down(a))
        c = self.e2(self.down(b))
        d = self.e3(self.down(c))
        c = self.d2(torch.cat([self.u2(d), c], 1))
        b = self.d1(torch.cat([self.u1(c), b], 1))
        a = self.d0(torch.cat([self.u0(b), a], 1))
        return x + self.out(a)


class Deep(nn.Module):
    """Mélyebb U-háló a csillagleszedőhöz: négyszer feleződik, így a fényes csillagok nagy udvarát is egyben látja. A csillag csak hozzáadhat
    fényt, ezért a kimenet lényegében nem világosabb a bemenetnél."""

    def __init__(self, c=(32, 56, 96, 128, 128), ch=3):
        super().__init__()
        self.enc = nn.ModuleList([block(a, b) for a, b in zip((ch, *c[:-1]), c)])
        self.up = nn.ModuleList([nn.ConvTranspose2d(b, a, 2, stride=2) for a, b in zip(c[:-1], c[1:])])
        self.dec = nn.ModuleList([block(2 * a, a) for a in c[:-1]])
        self.down, self.out = nn.MaxPool2d(2), nn.Conv2d(c[0], ch, 3, padding=1)
        nn.init.zeros_(self.out.weight)
        nn.init.constant_(self.out.bias, .01)

    def forward(self, x):
        skip, y = [], x
        for i, e in enumerate(self.enc):
            y = e(y if i == 0 else self.down(y))
            skip.append(y)
        for i in range(len(self.dec) - 1, -1, -1):
            y = self.dec[i](torch.cat([self.up[i](y), skip[i]], 1))
        return x - nn.functional.leaky_relu(self.out(y), .05)  # szivárgó, hogy tanulás közben ne haljon el


def export(net, path, ch=3):
    net = net.eval().cpu()
    torch.onnx.export(net, (torch.zeros(1, ch, 256, 256),), path, input_names=["be"], output_names=["ki"], opset_version=17, dynamo=False,
                      dynamic_axes={q: {2: "magas", 3: "szeles"} for q in ("be", "ki")})  # a csempe mérete szabad, a fitsfighter/gep.py ezeken a neveken rögzíti
