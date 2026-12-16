# m5
AnkerMake M5 (FDM, bed-slinger, direct-drive extruder). Build volume 235 x 235 x 250 mm.
Nozzle 0.4 mm brass as shipped (0.2-0.8 mm nozzles exist), filament 1.75 mm. Hotend up to 260 C,
PEI-coated flexible steel plate heated up to 100 C. Up to 500 mm/s travel / 2500 mm/s^2 is the
advertised top speed; quality prints are usually far slower. 7x7 automatic bed levelling,
built-in camera (time-lapse, first-layer checks), filament runout sensor, power-loss recovery.
Slicer: AnkerMake Studio (based on PrusaSlicer); files are G-code (.gcode). Prints are sent
from the slicer over Wi-Fi or from a USB drive. Not an enclosed printer: ABS/ASA warp without
an enclosure and need good ventilation.

# materials
PLA: easiest. Nozzle 200-220 C, bed 55-60 C, fan 100 %. Stiff, softens at about 55-60 C (not
for hot cars). PETG: tougher, slight flex, heat to about 75 C. Nozzle 230-250 C, bed 70-85 C,
fan 30-60 %, strings more; on PEI use glue stick or a little slower first layer so it doesn't
weld to the plate. TPU (95A): flexible. Nozzle 210-230 C, bed 40-60 C, print slowly (15-30
mm/s), little retraction; direct drive helps. ABS/ASA: strong, heat resistant to about 95 C,
nozzle 240-260 C, bed 90-100 C, needs an enclosure and ventilation (fumes); ASA survives UV
outdoors. Keep filament dry: PETG, TPU and nylon absorb water (popping, stringing, rough
surface) - dry them in a filament dryer (PLA 45-50 C, PETG 60-65 C, TPU 50-55 C, 4-6 h).

# design
Walls: at least 2 lines thick (0.8-1.2 mm with a 0.4 nozzle); 1.6-2.4 mm for strength.
Overhangs up to about 45 degrees print without supports; steeper needs supports or a chamfer.
Bridges up to roughly 10-30 mm are fine. Holes: vertical holes come out about 0.1-0.3 mm small;
design them 0.2-0.3 mm bigger, or drill. Horizontal holes: use a teardrop or flat top.
Fits: press fit 0.1-0.15 mm clearance, sliding fit 0.2-0.3 mm, loose 0.4-0.5 mm per side.
Minimum feature about 0.8 mm; text at least 1 mm deep/raised and 5 mm tall. Chamfer the bottom
edge (0.4-0.6 mm) against elephant's foot. Fillet inside corners for strength. Parts are
weakest between layers: orient so the load runs along the layers, not across them.
Threads: model M6 and larger, or use heat-set inserts / nuts in hexagonal pockets for screws.

# orientation
Put the largest flat face on the bed. Minimise supports and overhangs. Strength across layers
is lowest (about 50-80 % of in-layer). Round parts: print standing for round holes. Text and
detail look best on top or on vertical faces. Split big models into parts that fit 235 x 235
x 250 mm and glue or pin them.

# settings
Layer height: 0.2 mm standard, 0.12-0.16 fine detail, 0.28 fast drafts (max about 75 % of the
nozzle). Perimeters 2-3, top/bottom layers 4-5 (about 0.8-1 mm). Infill 10-20 % for looks,
25-40 % for strength (gyroid or cubic); more walls add more strength than more infill.
First layer: slower (20-30 mm/s), slightly hotter, 100 % line width or more. Brim for small
contact areas or tall thin parts, raft rarely. Supports: tree/organic supports use less
material and come off cleaner; top Z distance about 0.2 mm. Retraction (direct drive): about
0.5-1.5 mm at 30-45 mm/s. Cooling: PLA full fan after layer 2-3.

# troubleshooting
Not sticking: clean the plate with dish soap and water (or IPA), re-level, slower and hotter
first layer, raise bed 5 C, brim. Warping/corners lifting: brim, draft-free room, enclosure for
ABS, glue stick, avoid big sharp corners. Stringing: dry the filament, lower nozzle temperature
5-10 C, more retraction, faster travel. Under-extrusion / gaps: partial clog, wet filament, too
fast, tangled spool, worn nozzle - cold pull or change the nozzle. Elephant's foot: bottom
chamfer, lower bed temperature, raise first-layer Z a bit. Layer shift: belts too loose,
something hit the head, too fast/accel too high. Blobs/zits: seam set to rear or aligned,
coasting/wipe. Spaghetti: the print came loose - fix adhesion; the camera can catch it early.
Clicking extruder: clog or nozzle too close on the first layer. Rough top surface: more top
layers, ironing. Ringing/ghosting: lower acceleration, tighten belts, sturdy table.

# calibration
Order: bed level (auto on the M5), Z offset / first-layer test, temperature tower, flow/extrusion
multiplier (single-wall cube, measure wall), retraction test, pressure advance / linear advance,
then speed tests. Recalibrate per filament brand.

# maintenance
Clean the PEI plate often (soap and water; never scrape it with metal). Check belt tension and
eccentric nuts monthly, clean the X/Y rods/rails, keep the nozzle wiped, replace the nozzle after
heavy use or abrasive filament (carbon fibre/glow need hardened steel). Update the firmware only
through the official AnkerMake app/slicer.

# safety
Never leave a print running unattended for long without the camera, and never modify the
hotend/heater or thermal runaway protection. Fumes: ventilate, especially for ABS/ASA. Let the
hotend (up to 260 C) and bed (up to 100 C) cool before touching. Keep a smoke detector nearby.
