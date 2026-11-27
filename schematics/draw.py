"""Draw the SunGuide wiring schematic into media/schematic.png.

    pip install schemdraw
    python schematics/draw.py
"""
import pathlib

import schemdraw
import schemdraw.elements as elm

OUT = pathlib.Path(__file__).resolve().parent.parent / "media"
schemdraw.config(fontsize=11, lw=1.2, bgcolor="white")
NOTE = "#c2410c"   # parts chosen in the design notes (orange)


def main():
    with schemdraw.Drawing(show=False) as d:
        d.config(unit=2.2)
        uno = elm.Ic(pins=[elm.IcPin(name="A0", side="top", slot="1/4"),
                           elm.IcPin(name="A1", side="top", slot="2/4"),
                           elm.IcPin(name="A2", side="top", slot="3/4"),
                           elm.IcPin(name="A3", side="top", slot="4/4"),
                           elm.IcPin(name="D10", side="right", slot="2/2"),
                           elm.IcPin(name="D9", side="right", slot="1/2"),
                           elm.IcPin(name="5V", side="left", slot="1/1"),
                           elm.IcPin(name="GND", side="bottom", slot="1/1")],
                     size=(14, 7), pinspacing=3.5, edgepadW=1.2, leadlen=0.6,
                     label="Arduino Uno\n(ATmega328P)", lblsize=13)
        d += uno

        names = {"A0": "bottom left", "A1": "top left", "A2": "bottom right", "A3": "top right"}
        rail_y = uno.A0[1] + 4.6
        xs = [uno.absanchors[p][0] for p in ("A0", "A1", "A2", "A3")]
        elm.Line().at((xs[0] - 1.5, rail_y)).to((xs[-1] + 0.4, rail_y))
        elm.Vdd().at((xs[0] - 1.5, rail_y)).label("+5 V (Uno 5V pin)")
        for p, x in zip(("A0", "A1", "A2", "A3"), xs):
            elm.Dot().at((x, rail_y))
            elm.Photoresistor().at((x, rail_y)).down().length(2.6).label(f"LDR\n{names[p]}", loc="bottom", ofst=(0.1, 0))
            node = d.here
            elm.Dot()
            elm.Line().down().toy(uno.absanchors[p][1])
            elm.Resistor().at(node).right().length(2.2).label("220 Ω", loc="top").color(NOTE)
            elm.Ground()

        # servos: signal from D9 / D10; power from a separate 5 V supply
        sx = uno.D9[0] + 5
        servos = {}
        for pin, name in (("D10", "tilt servo\nSG90"), ("D9", "pan servo\nSG90")):
            sv = elm.Ic(pins=[elm.IcPin(name="SIG", side="left", slot="1/1"),
                              elm.IcPin(name="+5V", side="right", slot="2/2"),
                              elm.IcPin(name="GND", side="right", slot="1/2")],
                        size=(3, 2.4), leadlen=0.6, label=name, lblsize=11).anchor("SIG").at((sx, uno.absanchors[pin][1]))
            d += sv
            servos[pin] = sv
            elm.Line().at(uno.absanchors[pin]).to(sv.SIG)
        vx, gx = servos["D9"].absanchors["+5V"][0] + 1.0, servos["D9"].absanchors["+5V"][0] + 2.2
        bot = uno.GND[1] - 1.6
        for sv in servos.values():
            elm.Line().at(sv.absanchors["+5V"]).tox(vx); elm.Dot()
            elm.Line().at(sv.absanchors["GND"]).tox(gx); elm.Dot()
        top_v = servos["D10"].absanchors["+5V"][1]
        top_g = servos["D10"].absanchors["GND"][1]
        sup_y = bot + 2.6
        elm.Line().at((vx, top_v)).toy(sup_y)
        elm.Line().at((gx, top_g)).toy(bot)
        # supply and reservoir capacitor between the rails
        elm.Line().at((vx, sup_y)).right().length(3.6)
        sx2 = d.here[0]
        elm.Dot().at((vx + 1.6, sup_y))
        elm.Capacitor(polar=True).at((vx + 1.6, sup_y)).down().toy(bot).label("470 µF", loc="bottom").color(NOTE)
        elm.BatteryCell().at((sx2, bot)).up().toy(sup_y).reverse().label("5 V, 2 A\nsupply", loc="bottom").color(NOTE)
        elm.Line().at((sx2, bot)).to((uno.GND[0], bot))
        elm.Dot().at((vx + 1.6, bot)); elm.Dot().at((gx, bot))
        elm.Line().at(uno.GND).down().toy(bot)
        elm.Dot().at((uno.GND[0], bot))
        elm.Ground().at((uno.GND[0], bot))
        # board 5 V from USB
        elm.Line().at(uno.absanchors["5V"]).left().length(1.4)
        elm.Label().label("from USB", loc="left")

        elm.Label().at((xs[0] - 2, bot - 2.4)).label(
            "Each LDR and its resistor form a divider: more light, higher voltage on the analog pin.   "
            "Orange: values chosen in the design notes (220 Ω dividers, separate servo supply, 470 µF).",
            loc="right", fontsize=10, halign="left")
        d.save(OUT / "schematic.png", dpi=170, transparent=False)


if __name__ == "__main__":
    main()
    print("schematic written to", OUT)
