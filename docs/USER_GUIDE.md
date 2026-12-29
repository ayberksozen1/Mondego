# Mondego user guide

Mondego is an English-language, 3D shipyard management game for the desktop. You take a vessel from a signed contract to handover. The same people, berths, materials and crane time have to serve every active project. Hiring a mechanic can get one vessel moving tomorrow, but the yard will pay that person's wage between jobs as well. This is the central decision the prototype lets you explore.

A release ZIP contains the editable Python game, its art and sound, and its tests. **Start the game with `src/mondego.py`.**

[Install and run](#install-and-run) · [First delivery](#your-first-delivery) · [Staffing](#hiring-and-assigning-people) · [Saves](#save-and-resume) · [Verification](#verification) · [Classroom use](#using-the-prototype-in-a-class)

## Install and run

Use a desktop computer with a graphical display and Python 3.11 or later. The automated tests run on Linux with Panda3D 1.10.16 under Python 3.12 and 3.13. Panda3D supplies the renderer, interface and audio support. The simulation tests and command-line analysis use the Python standard library.

Extract the **whole ZIP** and open a terminal in the folder containing `README.md`, `build.py` and `src/`. Keep the launcher, `src/yard_sim/` and `src/assets/` together. You can run these commands without activating a virtual environment.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install panda3d==1.10.16
.\.venv\Scripts\python.exe src/mondego.py
```

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install panda3d==1.10.16
.venv/bin/python src/mondego.py
```

The game starts fullscreen at the display resolution. **F11** switches to a resizable window and back. In Thonny, select the interpreter that has Panda3D installed and run `src/mondego.py`. From a terminal, add `--version` to the launch command to check that you opened the intended package. It prints the version, such as `Mondego 1.0.0`.

## Start a campaign

Select a difficulty first, then a mode. **Normal → Free Play** is a useful starting point for the guided first delivery. **Timed Mode** gives you a choice between reaching a net-cash target and delivering a flagship newbuild. Either the 55 m civil flagship or the 50 m naval flagship qualifies for the flagship objective. **Developer mode** supplies effectively unlimited funding for trying equipment, menus and facilities. Its saves are separate. Under the modes, **Rules** chooses between the game's rules, under which a hull alone may take the whole crew, and the simulation rules, under which one hull takes at most about one worker for every two metres of its length (0.54 per metre, from published crews on one hull); the workers no hull can take wait for the next. A restart offers the rules of the campaign it replaces, and a save keeps them.

| Difficulty | Starting cash | Initial maintenance | Contract delivery time | Net-cash target | Net-cash deadline | Flagship deadline |
|---|---:|---:|---|---:|---:|---:|
| Easy | €560,000 | 94/100 | +40% of build time, +4 days | €1,000,000 | Day 165 | Day 430 |
| Normal | €450,000 | 85/100 | +25% of build time | €1,350,000 | Day 220 | Day 485 |
| Hard | €340,000 | 76/100 | 2 days shorter | €1,650,000 | Day 325 | Day 520 |
| Expert | €260,000 | 66/100 | 4 days shorter | €1,900,000 | Day 440 | Day 650 |

**Contract delivery time** is added to the standard deadline: the vessel's nominal build time plus a few days that vary by offer. The extra time on Easy and Normal leaves room for a second project in the yard, because automatic crews share the same people between projects. A contract counts its delivery time from the day you sign: while an offer stays open, its due date moves forward one day each day. A public tender keeps the fixed date its program announced.

The net-cash and flagship deadlines apply to their respective timed objectives. For the cash objective the game subtracts outstanding loan principal and customer payments already received on unfinished contracts from the cash balance. A deposit can fund a build before that money counts toward victory. [Campaign settings](../src/yard_sim/catalogs/campaign.py) · [Objective calculation](../src/yard_sim/simulation/yard/session.py)

## The yard assistant

New **Easy** and **Normal** campaigns start with the yard assistant on. It takes routine bookings off your hands, so you can concentrate on the decisions the game is about: which contracts to sign, whom to hire and when to hand a vessel over.

| Assistant task | What it does |
|---|---|
| Crew assignments | Puts free workers, naval architects and specialists on projects each morning. |
| Materials | Orders what each project stage needs, engines included, and tops up stock within a daily limit (€25,000 unless you choose another). |
| Inspections and tests | Books hull inspections and repairs, quality audits and their repairs, rework and acceptance tests as soon as a project is ready for them. |
| Upkeep | Schedules maintenance, orders crane repair kits, calls the waste tanker and cleans polluted water before the environmental authority steps in. |

The assistant leaves three days of running costs in cash when it orders stage materials or pays for maintenance, waste removal or cleanup. Inspections, repairs, acceptance tests and crane repair kits go ahead without that reserve, because projects cannot be delivered and paid without them. It never signs or declines a contract, hires or dismisses anyone, answers a customer request, books an optional interim inspection or delivers a vessel. Its stage-material, inspection, test and upkeep bookings appear in the log as "Assistant · …". Crew assignments keep their "Auto-assigned · …" lines and daily stock top-ups their "Auto-purchasing · …" lines. Switch each task on or off in **Today → Automation**. Hard and Expert campaigns, Developer mode and saves from earlier versions start with the assistant off, and the same switches turn it on there. [Assistant rules](../src/yard_sim/simulation/yard/assistant.py)

When you sign a contract, the assistant orders the first stage's missing materials at once, so they are on their way before the next shift. Automatic crews then assign the naval architect and workers at the start of the next shift, and the project card says so. If every naval architect is busy on another project, Today suggests hiring one, and its **Hire** button hires one and assigns them in one click; a sea trial that lacks crew gets the same button for the missing roles. The row's tooltip shows the cost before you click. A project waiting in a full workshop's queue does not hold workers it cannot use. They work on the project at the station, and the queued project is staffed again shortly before the station frees up.

## Your first delivery

With the yard assistant on, steps 2 to 5 largely run by themselves: the assistant orders the stage kit when you sign and books the inspections, automatic crews staff the project from the next shift, and the guide's **Advance to day N** button moves the work on. Right after signing, the guide step reads **Start work next shift**. The steps below describe what happens in either case, and what to do with the assistant off.

1. **Choose the work.** Open **Contracts** or **Today → Review contract**. Compare the advance, the due date if signed today, the expected finish and the materials required to start. The expected finish is green with a comfortable margin, amber when the margin is tight and red when the forecast is on or after the due date. With automatic crews, the forecast shares the crew and the workshops with the projects already in the yard. With manual crews, it assumes the crew free today stays on the project. Random supplier delays and rework after a failed inspection can still add days, so a green contract is the safe choice. **Material list** shows the requirements for the whole vessel. Select **Accept the contract** when you are ready.
2. **Staff the selected vessel.** With automatic crews on, this happens at the start of the next shift. Otherwise, open **Production**, select the vessel by name, and choose **Team**. Assign a naval architect and production workers. The Team screen shows what is free and what this project already holds. Check the vessel name here when managing two contracts at once.
3. **Supply the next stage.** Read the first blocker on the project card. If stock is short, use **Compare suppliers** for the stage kit and check its arrival date before ordering. An order in transit will appear under **Track shipment**. Buying the same stock twice costs cash and does not make the first shipment arrive sooner.
4. **Run a shift.** **Today → Prepare Next Shift** lets you review proposed staffing and orders. Approving selected orders commits cash immediately. Advance the day when ready, then inspect the project card for work completed, material issued and the next decision.
5. **Inspect and move the vessel.** Follow **Help → First delivery** or the highlighted action in **Production**. Hull inspection can reveal rework. Allow time and money for it. Different vessels take different routes through launch, outfitting, sea trials and acceptance. A powered vessel may need a crew booking and a suitable tide window.
6. **Hand over and check the accounts.** Once the vessel meets its acceptance requirements, deliver it and open **Finance → Invoices**. The handover creates the final invoice. The date the customer pays can be later than the date the vessel leaves.

For a reproducible example, the guided regression starts a Normal campaign with seed 2 and builds the 3 m canoe. One architect and two workers start the project. The run exercises inspection and handover and delivers on day 9 against a day-12 deadline. That timing belongs to this particular run. [First-delivery replay](../tests/check_first_delivery_guide_3d.py)

## Hiring and assigning people

Choose the action according to who should receive the new employee.

| What you want to do | Where to go | What changes |
|---|---|---|
| Add someone to the yard | **Crew**, then the relevant department and role | A hire enters the yard's workforce and payroll. An available worker can be placed later. |
| Use an existing employee on a vessel | **Production → select project → Team → Assign** | The employee moves from the available pool to the selected project. |
| Recruit directly for a vacancy | The role's **Hire & assign** button on the project | One successful operation pays the recruitment fee and assigns one person to that vessel. |
| Move someone to another project | Unassign them from the first project, then open the second project's **Team** screen | The worker remains employed. The available and assigned counts change. |
| End employment | Open the role in **Crew** and choose **Dismiss** | The screen checks availability and any applicable dismissal cost. Release an assigned worker or resolve a reservation first. |

**Which department owns the role?**

- **Workshop trades** cover welding, composites, mechanical work, electrical work and carpentry. Select the trade and experience grade when hiring. A mechanical workshop worker and a mechanical engineer fill different posts.
- **Project and technical staff** include naval architects, mechanical engineers, industrial designers and interior designers. The Team screen lists the disciplines needed for the selected vessel and stage. Large yachts can require several disciplines at once. Research engineers work on the research programme through the R&D centre.
- **Office staff** provide yard-wide services such as accounting, procurement, quality control and management. Manage their employment from **Crew → Office**. An office appointment can affect several projects without taking a place in a vessel's production crew.
- **Sea trial crew** include captains, marine engineers, deckhands and divers. Open a role card to hire or dismiss. The booking system reserves the required sailing crew for the test date. A diver can be assigned to an eligible vessel for underwater work or trial support.
- **Protection** is a department under **Crew**. Open it to hire or dismiss a safety specialist or security guard. The role cards also provide access to the relevant safety or security screen.

If a button is unavailable, inspect its explanation. Common reasons include insufficient cash, a fully staffed role, an employee already booked elsewhere, a stage that no longer needs that specialty, and an unopened research centre. **Help → Personnel** explains the roles and links to hiring. The top-left **Search** accepts queries such as `hire diver` and `dismiss electrician`.

## Managing the yard

| Screen | Decision it supports |
|---|---|
| **Today** | Review the next decision, prepare the shift and identify work that needs your attention. |
| **Contracts / Production** | Compare newbuild and refit offers. Check the current stage, project team, material shortage, inspection or delivery requirement. |
| **Inventory** | Compare suppliers, prices and lead times. Track incoming stock, order project kits and set stock alerts. |
| **Operations** | See berth occupancy and return reservations. Check crane bookings, competing lifts and refit movements. A crew with sufficient materials can still have to wait for the crane. |
| **Facilities** | Expand a slipway, berth or workshop and review maintenance. Large hulls can require the mega yard and dry dock. Construction takes time before the capacity becomes usable. |
| **Impact** | Review safety, pollution, waste and workforce conditions. Maintenance, staffing and environmental decisions can change exposure to incidents and disruptions. |
| **Finance** | Check cash, debt, invoices, wages and utility bills. The yard pays its full workforce each shift, including idle staff. An individual project's wage allocation is its share of that payroll. |
| **Help / Search** | Find personnel responsibilities or open **Boat types**. Select a vessel for its materials and propulsion. Catalogue filters cover leisure and tourism, work and transport, and naval vessels. |

A returning refit can reserve a berth while the vessel is ashore. If a seemingly empty berth cannot take a new job, check **Facilities → Berths** before expanding the yard. When planning two deliveries close together, check the crane schedule, next shipment and available sea trial crew as well as each project's percent complete.

The catalogue contains **72 designs** across three groups of 24 vessels each. You can browse leisure and tourism, work and transport, or naval vessels. A three-metre canoe and a 55 m flagship have different staffing, launch and outfitting requirements. [Vessel catalogue](../src/yard_sim/catalogs/vessels.py)

## Time, weather and the harbor

Use **N** to advance a day, **Space** to toggle automatic progression, and **1**, **2** or **4** to select speed. At 1× a full manual day spans 96 seconds and waits at 23:59 for your decision. In Auto a full day spans four seconds at 1×. **Next decision** advances up to seven days and stops when you need to make a decision, which is useful when following a project. Right-drag to rotate the camera, use the mouse wheel to zoom over the harbor or scroll a list, and press **C** to return to the overview. **F1** opens help. **G** opens the screen guide, which marks each part of the harbor screen with a numbered arrow and says what it does; **G** or **Esc** closes it. It is also under **Help → Start here** and in the game menu.

The weather and tide cards share the game clock. Click **Weather** for the forecast and **Tide** for hourly water levels in metres above chart datum. Vessel draft and under-keel clearance affect trial access. From the forecast, **Window planner** shows, for each open project, the next seven shifts, starting with tomorrow's: the weather, the hours of a launch or a dry-dock float-out that fit the tide in the day's shift, and the departure hour of a sea trial, or what holds each of them. It leaves out crane bookings, free berths, crews and inspections, and it follows the forecast, which can change. A launch waiting in the crane queue has a **Launch windows** link to its own plan, and when only the forecast or the tide holds the next launch, **Today** says so and opens the planner. **Marine record** counts the storm, strong-wind and foggy days of the shifts worked so far, the days on which a sea trial could not have sailed and the crane job-days that wind or storms held, for a debriefing. At low water the shore exposes rocks and gravel. At night the pier lights, lighthouse and buoy lanterns help distinguish the entrance from the quay.

**Reading the entrance buoys.** Look from open water toward the yard. Pass between the two marks across the berth entrance. Keep the red cylindrical topmark to port (left) and the green conical topmark to starboard (right) as you enter. This follows the IALA Region A convention used in Portugal. When the yard extends farther out, the pair moves seaward to stay clear of the pier or breakwater. Commissioning the dry dock adds a second pair for its deep-water approach, west of the detached breakwater. Each buoy stays at its mooring as the water level changes. At night the lantern flashes in the buoy's own colour.

Weather and tide use different sources. The Figueira da Foz weather profile samples 10,957 complete daily CERRA records from 1991–2020. Fog frequencies use observations from Barra do Mondego. The introductory week has its own schedule. The tide model uses seasonal reference extrema, a semidiurnal cycle and spring–neap variation with a game-specific starting phase. Treat the displayed height as a simulation value for the game day. The weather source file records the dataset, transformations, attribution and licence. [Weather data and attribution](../src/assets/settings/figueira_weather_source.txt) · [Tide model](../src/yard_sim/tides.py)

The tide parameters use the port's seasonal levels and the Portuguese Hydrographic Institute's spring and neap ranges. These references also identify the port and edition to use if adapting the model for another coast. [Figueira da Foz 2026 tide tables](https://portofigueiradafoz.pt/uploads/PortoFigueiraFoz_Tabela2026.pdf#page=6) · [Instituto Hidrográfico, p. 197](https://loja.hidrografico.pt/ln/web/wp-content/uploads/2023/11/TabelaMare_I_2026_signed.pdf#page=197)

## Save and resume

Open **Menu → Save game** for a manual save and **Menu → Load game** to resume or inspect a checkpoint. The game stores its regular manual save at `~/Mondego/mondego.json` and its rolling daily checkpoints in the adjacent `autosaves/` directory. Here `~` means your operating system's user home. Developer games use `~/Mondego/developer/`.

A saved game carries contracts, project assignments, stock, facilities, finances and the clock. The picker can also offer recent daily checkpoints associated with a manual save. For a classroom comparison, save before a staffing decision and return to that point to try a second strategy. [Campaign schema](../src/yard_sim/storage/schema.py)

## Verification

Run `python tests/run_all.py --quick` from the extracted folder to check the simulation without a graphics display. The [test guide](../tests/README.md) covers the full suite, including checks of the 3D interface.

## Using the prototype in a class

One exercise is to give two projects access to the same group of workers. Ask the player to choose between hiring, transferring a worker and accepting a delay. Record the initial cash, available staff and forecast completion dates. Advance the same number of shifts from the same save for each strategy, then compare actual progress, cash and the decisions the player made. Note the release, difficulty, save and starting day so another group can repeat the exercise.

For a scheduling study, `python src/mondego.py --experiment --help` describes the headless experiment runner. It can compare scheduling policies on a common order portfolio. `python src/mondego.py --validate-field --help` describes how to compare those results with observed order completions using real order identifiers. These tools analyse yard operations. A study of student decisions or learning needs its own observation and assessment method.

Staff costs, incident probabilities and productivity modifiers are editable model assumptions. Document which parameters have been calibrated and the source of each measurement when using the game in a paper. A successful regression replay establishes that a given input produces the expected software behaviour. Claims about real-yard accuracy or student learning require corresponding field or learner evidence.

## Troubleshooting

| Symptom | Check |
|---|---|
| Python reports that `panda3d` or `direct` is missing | Run the install command with the same virtual environment's Python that launches the game. The `direct` modules are included with Panda3D. |
| The launcher cannot import `yard_sim` or find its assets | Extract the whole ZIP again, open the folder containing `README.md` and run `src/mondego.py` from there. |
| An old campaign is missing from Load | Check whether you opened Developer mode, and which operating system account owns the save directory. |
| A staffed project is idle | In the selected project's Production card, check the stage kit, required discipline, inspection, crane or berth booking and weather window. The first blocker identifies the next decision. |
