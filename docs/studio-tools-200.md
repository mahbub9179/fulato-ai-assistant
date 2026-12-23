# The 200 professional editing tools: what FULATO has

A list of 200 tools of a professional video editor, and where each one stands in FULATO's Video Studio.
**Have: 141. Partly: 48. Not in: 11.**

"Have" means the tool is in the studio. "Partly" means a smaller version, with what is missing in the note.
FULATO's tools are its own code and design; they are not the same algorithms as those of any other program.
The phone has most editing, colour, effect and audio tools; the ones that need FFmpeg or AI models need the PC.

## Media

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 1 | Media pool, bins, smart bins | Have | Media › Bins |  |
| 2 | Copy with checksum | Have | Media › Copy a card or folder |  |
| 3 | Metadata editor and slate details | Have | Media › Details |  |
| 4 | Audio sync | Partly | Media › Multicam | Lines files up by their sound. Not by timecode |
| 5 | Scene cut detection | Have | Media › Shot finder |  |
| 6 | Proxy files | Have | Media |  |
| 7 | Optimised media and render cache | Partly | Media, Edit | Proxies and baked copies; there is no separate cache to manage |
| 8 | Speech to text | Have | Captions, Media › Spoken words |  |
| 9 | Smart bins, keyword and people tags | Partly | Media › Smart bins | People are typed in; faces are not recognised |
| 10 | Clip attributes | Have | Media › Details |  |
| 11 | Stereo 3D | Partly | Media › Details | Reads side by side and similar files. No depth controls or 3D export |
| 12 | Super scale | Have | AI tools, Photo | Needs the free upscale model, already on the PC |
| 13 | Media management | Have | Media › Gather this project |  |
| 14 | Timeline compare, EDL and XML | Partly | Deliver, Production | EDL, FCPXML and OTIO in and out, compare versions, change list. AAF needs the pyaaf2 package |
| 15 | Multi-user clips and bin locking | Partly | Production, Media | Bins can be locked and another open window is named. No editing by several people at once |

## Photo

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 16 | Albums, rating, flags and colours | Have | Photo |  |
| 17 | LightBox | Have | Photo |  |
| 18 | Live camera tethering | Partly | Photo | Watches the folder a camera program saves to. No direct USB control |
| 19 | RAW photos | Partly | Photo | Opens the full-size preview inside the RAW file, not the sensor data |
| 20 | Non-destructive crop | Have | Photo |  |
| 21 | Photo nodes and shared nodes | Have | Photo |  |
| 22 | Photo LUTs and effects | Have | Photo |  |

## Cut

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 23 | Two timelines | Have | Cut |  |
| 24 | Source tape | Have | Cut |  |
| 25 | Source overwrite and smart insert | Have | Cut |  |
| 26 | Smart indicator | Have | Cut |  |
| 27 | Append, place on top, ripple overwrite | Have | Cut |  |
| 28 | Close up | Have | Cut |  |
| 29 | Sync bin | Have | Cut |  |
| 30 | Trim editor | Have | Cut |  |
| 31 | Boring detector | Have | Cut |  |
| 32 | Live replay and ATEM | Not in |  | Needs broadcast hardware |
| 33 | Speed change and fast review | Have | Cut |  |
| 34 | Smart reframe | Have | AI tools, Deliver |  |
| 35 | Quick export with upload | Partly | Deliver | Ready sizes for each site. Uploading is done by you |
| 36 | Floating inspector | Have | Edit |  |
| 37 | Subtitles from speech | Have | Captions |  |

## Edit

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 38 | Selection | Have | Edit |  |
| 39 | Trim mode | Have | Edit |  |
| 40 | Dynamic trim | Have | Edit, Shift+W |  |
| 41 | Blade and split | Have | Edit |  |
| 42 | Insert, overwrite, replace, fit to fill | Have | Edit |  |
| 43 | Ripple, roll, slip, slide | Have | Edit |  |
| 44 | Swap clips | Have | Edit, Cut |  |
| 45 | Position lock and linked selection | Have | Edit |  |
| 46 | Snapping | Have | Edit |  |
| 47 | Multicam viewer | Have | Cut › Angles | Up to 25 angles |
| 48 | Compound clips | Have | Edit |  |
| 49 | Adjustment clips | Have | Edit |  |
| 50 | Multi-user timelines | Not in |  | Needs a shared server |
| 51 | Transform, anchor, pitch and yaw | Have | Edit inspector |  |
| 52 | Crop and soft edges | Have | Edit inspector |  |
| 53 | Dynamic zoom | Have | Edit inspector |  |
| 54 | Blend modes | Have | Edit, Effects |  |
| 55 | Retime controls and curve | Have | Edit |  |
| 56 | Optical flow | Have | Edit › Speed |  |
| 57 | Stabilisation | Partly | AI tools | From the picture. Not from gyro data |
| 58 | Lens correction | Have | Effects |  |
| 59 | Keyframe and curve editor | Have | Edit, Effects |  |
| 60 | Stacked timelines | Partly | Projects | A project can sit inside another. No tabs side by side |
| 61 | Markers with length and notes | Have | Edit |  |
| 62 | Text+ and spell check | Have | Effects, Edit | The spell check is the one of the browser |
| 63 | Lottie and OGraf | Partly | Media | Lottie files become see-through video. No OGraf |
| 64 | Subtitle editor and moving subtitles | Have | Captions |  |
| 65 | Paste attributes | Have | Edit |  |
| 66 | Inspector tabs | Have | Edit |  |
| 67 | Render in place | Partly | Edit | Single tools bake a copy; not a whole clip with everything on it |
| 68 | Effect library | Partly | Effects | FULATO's own effects. OpenFX plug-ins cannot be loaded |

## Effects

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 69 | Node editor | Have | Effects |  |
| 70 | Merge | Have | Effects |  |
| 71 | Delta keyer | Partly | Effects | Chroma keyer with clean plate, spill and matte tools |
| 72 | Chroma and luma keyers | Have | Effects |  |
| 73 | Clean plate | Have | Effects |  |
| 74 | Point tracker | Have | Effects, Color |  |
| 75 | Planar tracker | Partly | Color › Tracker | Follows place, size and turn; perspective is limited |
| 76 | 3D camera tracker | Have | Effects › 3D scene | Clips up to 30 seconds |
| 77 | Surface tracker | Not in |  | No free model for bending surfaces is built in |
| 78 | Masks | Have | Effects |  |
| 79 | Paint and clone | Have | Effects |  |
| 80 | 2D and 3D text | Have | Effects |  |
| 81 | Vector shapes | Have | Effects |  |
| 82 | Particles | Have | Effects |  |
| 83 | 3D workspace | Have | Effects › 3D scene |  |
| 84 | 3D files | Partly | Effects › 3D scene | GLB, FBX, OBJ, STL, PLY and USD. No Alembic |
| 85 | Displace, warp, morph, flow nodes | Partly | Effects | Displace and warp. Morph is a transition; no flow nodes |
| 86 | Curve editor and sound-driven motion | Have | Effects |  |
| 87 | Expressions | Have | Effects |  |
| 88 | Macros | Have | Effects |  |
| 89 | Motion graphics library | Partly | Effects | Own shapes, duplicate and pattern nodes, a smaller set |
| 90 | VR and 360 | Partly | Effects | A flat view and tiny planet from 360 video. No headset view |
| 91 | Glow, trails, time tools | Partly | Effects, Edit | Glow and trails as nodes; time is changed on the clip |
| 92 | Noise and generators | Have | Effects |  |
| 93 | Depth map | Partly | Effects › Depth fog, Cine focus | You draw where the focus is. No depth model is installed |
| 94 | Scripting | Partly | Effects | Formulas only. No Lua or Python scripts, for safety |
| 95 | Render farm | Not in |  | One PC |
| 96 | 3D materials | Have | Effects › 3D scene |  |

## Color

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 97 | Node editor | Have | Color |  |
| 98 | Layer view and clip versions | Have | Color |  |
| 99 | Primary wheels | Have | Color |  |
| 100 | Primary bars | Have | Color |  |
| 101 | Log wheels | Have | Color |  |
| 102 | HDR zone wheels | Have | Color |  |
| 103 | RGB mixer | Have | Color |  |
| 104 | Noise reduction | Partly | Color | Within each picture. Not across pictures over time |
| 105 | Curves and soft clip | Have | Color |  |
| 106 | Hue curves | Have | Color |  |
| 107 | Colour warper | Have | Color |  |
| 108 | Colour slices | Have | Color |  |
| 109 | Qualifier | Have | Color |  |
| 110 | Windows | Have | Color |  |
| 111 | Window tracker | Have | Color |  |
| 112 | Depth map | Not in |  | Needs a depth model that is not installed |
| 113 | Blur, sharpen, mist | Have | Color |  |
| 114 | Sizing | Have | Color |  |
| 115 | Camera RAW | Partly | Color | Colour spaces of the cameras. No RAW video decoding |
| 116 | Shot match and colour chart | Partly | Color | Shot match and a colour matrix. The chart is not found by itself |
| 117 | Auto colour | Have | Color |  |
| 118 | Waveform | Have | Color |  |
| 119 | Parade | Have | Color |  |
| 120 | Vectorscope with skin line | Have | Color |  |
| 121 | Histogram | Have | Color |  |
| 122 | CIE diagram | Have | Color |  |
| 123 | Gallery, stills, split compare | Have | Color |  |
| 124 | Dolby Vision, HDR10+, HDR Vivid | Partly | Production › Turnover and Archive | Finished Dolby Vision or HDR10+ data can be put into a master with a free outside program. FULATO does not make that data |
| 125 | Colour space transform, ACES | Partly | Color | Camera spaces to and from the working space. Not the official ACES output |
| 126 | LUT browser and maker | Partly | Color | Browse, use and save .cube files. No DCTL |
| 127 | LightBox | Have | Color |  |
| 128 | Trims for several masters | Not in |  | One grade for one film; make a version instead |

## Audio

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 129 | Many tracks and track folders | Partly | Audio, Edit | Many tracks and buses. Tracks fold, but there are no folders |
| 130 | Focus mode | Not in |  | Not made |
| 131 | Mixer and buses | Have | Audio |  |
| 132 | Six-band equaliser | Have | Audio |  |
| 133 | Dynamics | Have | Audio |  |
| 134 | Re-recording lines | Have | Audio |  |
| 135 | Sound library | Have | Edit › Audio |  |
| 136 | Elastic sound | Have | Audio |  |
| 137 | Fades on many clips | Have | Audio |  |
| 138 | Loudness of clips | Have | Audio |  |
| 139 | Tone match | Have | Audio |  |
| 140 | De-esser, de-hummer, noise reduction | Have | Audio |  |
| 141 | Reverb, delay, chorus, flanger, phaser, pitch, distortion | Have | Audio |  |
| 142 | Effect chains | Have | Audio |  |
| 143 | Tone and noise | Have | Audio |  |
| 144 | Loudness meters | Have | Audio |  |
| 145 | Automation | Partly | Audio | Volume and pan are recorded. Not EQ or effect settings |
| 146 | Surround sound | Partly | Deliver › Sound | 5.1 and 7.1 files are spread from the stereo mix. No Atmos |
| 147 | Sound follows the face | Have | Audio | Left and right only |
| 148 | Layered takes | Partly | Audio | Every take is kept as its own clip. No comping view |
| 149 | Fixed playhead and scrollers | Not in |  | Not made |
| 150 | VST3 and AU plug-ins | Not in |  | Cannot run inside the page |
| 151 | Dialogue leveler | Have | Audio |  |
| 152 | Find sounds and beats | Have | Audio |  |

## Deliver

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 153 | Render queue | Have | Deliver |  |
| 154 | Presets for sites | Have | Deliver |  |
| 155 | Vertical and square | Have | Deliver |  |
| 156 | Formats | Partly | Deliver | MP4, HEVC, AV1, ProRes, DNxHR, PNG, TIFF, DPX, EXR. EXR holds ordinary colours. DCP, IMF, BRAW, R3D and ARRIRAW need a free outside program |
| 157 | Each clip on its own | Have | Deliver |  |
| 158 | Burnt-in information | Have | Deliver |  |
| 159 | See-through export | Have | Deliver |  |
| 160 | Apple Immersive and VR export | Not in |  | Not made |
| 161 | Remote render and cloud | Not in |  | FULATO works on this PC only |

## AI

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 162 | Search in media | Partly | Media | Finds spoken words, names and keywords. Not things in the picture |
| 163 | Smart mask | Partly | AI tools | Cuts out people and main subjects. No click-to-pick object mask |
| 164 | Cine focus | Partly | Effects | The focus area is drawn, not found by depth |
| 165 | Ultra sharpen | Partly | Effects, AI tools | Sharpen node and the upscale model |
| 166 | Motion deblur | Partly | Effects | Sharpens along one direction. No AI model |
| 167 | Face age | Partly | Effects › Face refinement | Skin and shape changes, not a generated face |
| 168 | Face reshaper | Have | Effects › Face refinement |  |
| 169 | Blemish removal | Have | Effects |  |
| 170 | Slate reading | Partly | Media | Needs a local model that sees pictures |
| 171 | Speech from text | Have | Captions, AI tools |  |
| 172 | Voice change | Partly | AI tools | Changes the character of a voice. Does not copy a person's voice |
| 173 | Voice isolation | Have | AI tools |  |
| 174 | Dialogue match | Partly | Audio | Matches tone and loudness, not the room |
| 175 | Automatic mix | Have | Audio |  |
| 176 | Music remixer | Partly | AI tools | Voice and music apart, then set their loudness |
| 177 | Music to a length | Have | Audio |  |
| 178 | Cut from a script | Have | Cut › Script cut |  |
| 179 | Automatic angle switch | Have | Cut › Angles | By sound, and by faces when the sound does not decide |
| 180 | Assistant and MCP | Partly | FULATO chat | FULATO can use MCP servers. It is not one itself |

## Looks

| # | Tool | State | Where | Note |
|---|---|---|---|---|
| 181 | Film look | Have | Effects |  |
| 182 | Beauty | Have | Effects |  |
| 183 | Relight | Partly | Effects | Lights are placed by hand on a flat picture |
| 184 | Object removal | Have | AI tools |  |
| 185 | Patch and dead pixel | Have | Effects |  |
| 186 | Deflicker | Have | AI tools |  |
| 187 | Flares and light rays | Have | Effects |  |
| 188 | Glow, halation, mist | Have | Effects |  |
| 189 | Camera shake and trails | Have | Effects |  |
| 190 | Lens, radial, directional and zoom blur | Have | Effects |  |
| 191 | Colour fringe and colour generator | Have | Effects |  |
| 192 | Edge lines | Have | Effects |  |
| 193 | Analog damage and stop motion | Have | Effects |  |
| 194 | Grain, noise, texture | Have | Effects |  |
| 195 | Warps, ripples, waves, dents | Have | Effects |  |
| 196 | Blanking fill | Have | Effects |  |
| 197 | Video collage | Have | Effects |  |
| 198 | Shadow, vignette, transform | Have | Effects |  |
| 199 | Sky replacement and dust | Partly | Effects | Whitish skies are often missed |
| 200 | Match move, surface tracker, lens reflections | Partly | Effects | Match move by camera or point track. No surface tracker |
