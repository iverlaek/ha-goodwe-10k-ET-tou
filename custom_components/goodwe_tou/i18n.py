"""Translations for the text the integration generates itself.

Home Assistant already translates the config/options dialogs through
``strings.json`` and ``translations/<lang>.json``. This module covers the text
the *integration* produces at run time: the planner's reasoning and notes, the
activity-log entries, the entity names and the messages the cards show. The
language is picked when the integration is installed (and can be changed in the
options), so one instance can speak Dutch or English.

Everything here is pure (no Home Assistant imports) so it is easy to test.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

#: The language used when nothing else is known.
DEFAULT_LANGUAGE = "nl"

#: The languages the integration speaks, in menu order.
LANGUAGES = ("nl", "en", "de")

_WEEKDAYS: dict[str, tuple[str, ...]] = {
    "nl": (
        "maandag",
        "dinsdag",
        "woensdag",
        "donderdag",
        "vrijdag",
        "zaterdag",
        "zondag",
    ),
    "en": (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ),
}

#: Every string the integration builds at run time, per language. ``{name}``
#: placeholders are filled in with :func:`translate`.
CATALOG: dict[str, dict[str, str]] = {
    "nl": {
        # -- entity names --------------------------------------------------
        "entity.activity_log": "Activiteitenlogboek",
        "entity.min_cell_voltage": "Laagste celspanning",
        "entity.plan": "Plan",
        "entity.deviation": "Afwijking",
        "entity.retries": "Herpogingen",
        "entity.profile": "Verbruiksprofiel",
        "entity.trust": "Betrouwbaarheid",
        "entity.prices": "Stroomprijzen",
        "entity.eco_mode": "ECO-modus",
        "entity.auto_replan": "Auto-herberekening",
        "entity.block_write": "Schrijven naar omvormer blokkeren",
        "entity.charge_control": "Laadregeling",
        "entity.charge_calibration_switch": "Batterijvermogen testen",
        "entity.charge_calibration_button": "Batterijvermogen test uitvoeren",
        "entity.window_power": "Venster {n} vermogen",
        "entity.window_days": "Venster {n} dagen",
        "entity.window_start": "Venster {n} start",
        "entity.window_stop": "Venster {n} stop",
        "entity.read": "Lezen van omvormer",
        "entity.apply": "Toepassen op omvormer",
        "entity.cheapest_hours": "Optimale prijzen berekenen",
        "entity.auto_eco": "Auto/ECO-modus",
        "entity.manual_override": "Handmatige override",
        "entity.remove_schedule": "Verwijder schema (handmatig)",
        "entity.manual_charge": "Handmatig laden",
        "entity.copy_today_to_tomorrow": "Kopieer vandaag naar morgen",
        "entity.copy_tomorrow_to_today": "Kopieer morgen naar vandaag",
        "entity.manual_discharge": "Handmatig ontladen",
        "entity.battery_chemistry": "Batterijchemie",
        "entity.price_source": "Prijsbron",
        "entity.battery_coupled": "Batterijkoppeling",
        "setting.battery_chemistry.lfp": "LFP (lithium-ijzerfosfaat)",
        "setting.battery_chemistry.nmc": "NMC (nikkel-mangaan-kobalt)",
        "setting.battery_chemistry.nca": "NCA (nikkel-kobalt-aluminium)",
        "setting.battery_chemistry.lto": "LTO (lithium-titanaat)",
        "setting.price_source.entsoe": "ENTSO-e / prijs-entiteit",
        "setting.price_source.tibber": "Tibber",
        "setting.battery_coupled.shared": "Gekoppeld op één aansluiting",
        "setting.battery_coupled.separate": "Gescheiden aansluitingen / fasen",
        # -- days and modes ------------------------------------------------
        "day.today": "vandaag",
        "day.tomorrow": "morgen",
        "day.yesterday": "gisteren",
        "mode.charge": "laden",
        "mode.discharge": "ontladen",
        "mode.hold": "vasthouden",
        # -- planner notes -------------------------------------------------
        "plan.no_prices": "Geen prijzen beschikbaar.",
        "plan.no_future_prices": "Geen toekomstige prijzen beschikbaar.",
        "plan.summary_empty": "Geen vensters nodig.",
        "plan.critical_cell_charge": (
            "Noodladen: laagste celspanning {voltage} mV is op/onder de "
            "veiligheidsdrempel ({threshold} mV). De batterij wordt opgeladen "
            "en ontladen wordt geblokkeerd tot de celspanning herstelt."
        ),
        "plan.overview": "Geplande tijdvakken \u2014 {parts}.",
        "plan.overview_day": "{day}: {items}",
        "plan.overview_item": "{verb} {start}\u2013{stop}",
        "plan.skipped_charge": (
            "Overnacht laden overgeslagen: de goedkoopste uren (gemiddeld "
            "\u20ac{charge:.3f}/kWh) zijn, met de laad-/ontlaadverliezen "
            "(RTE {rte:.0f}%), niet goedkoper dan het duurste uur "
            "(gemiddeld \u20ac{reference:.3f}/kWh)."
        ),
        "plan.already_target": "Batterij staat al op het doel ({soc:.0f}%).",
        "plan.charge_note": (
            "Batterij {soc:.0f}% \u2192 doel {target:.0f}%. Met het verbruik "
            "van {standby:.1f} kW tot en tijdens de laaduren en de "
            "laadverliezen (RTE {rte:.0f}%) is in dit venster ongeveer "
            "{kwh:.1f} kWh laadcapaciteit beschikbaar."
        ),
        "plan.no_cheap_hours": (
            "Batterij {soc:.0f}%; er zijn nu geen goedkope uren om naar het doel "
            "{target:.0f}% te laden."
        ),
        "plan.charge_worth_it": (
            "Laden is naar verwachting \u20ac{saving:.2f} goedkoper: "
            "\u20ac{cost:.2f} in plaats van \u20ac{baseline:.2f} als de batterij "
            "met rust wordt gelaten."
        ),
        "plan.charge_not_worth_it": (
            "Laden overgeslagen: met het gemeten verbruik kost laden "
            "\u20ac{cost:.2f}, niet beter dan \u20ac{baseline:.2f} als de "
            "batterij met rust wordt gelaten."
        ),
        "plan.hold_worth_it": (
            "Batterij vasthouden tot {stop} is naar verwachting "
            "\u20ac{saving:.2f} goedkoper: \u20ac{cost:.2f} in plaats van "
            "\u20ac{baseline:.2f} als de omvormer de batterij zelf laat "
            "verbruiken."
        ),
        "plan.morning_peak_charge": (
            "Laden van 00:00 tot 06:00 geeft de langzame laatste 20% de tijd om "
            "vol te worden; de ochtendpiek (05:00\u201311:00) blijft voor "
            "zelfverbruik. Doerladen is ok\u00e9 omdat deze uren tot de "
            "goedkoopste horen."
        ),
        "plan.battery_cost_note": (
            "Inkoopprijs is met \u20ac{cost:.3f}/kWh verhoogd voor "
            "batterijkosten. Terugleveren uit de batterij gebeurt alleen als de "
            "spread (verkoopprijs \u2212 inkoopprijs) minstens "
            "\u20ac{spread:.2f}/kWh is."
        ),
        "plan.export_spread_note": (
            "Terugleveren toegestaan: de duurste uren halen "
            "\u20ac{price:.3f}/kWh; de spread van \u20ac{actual:.3f}/kWh "
            "(verkoopprijs \u2212 inkoop \u20ac{buy:.3f}/kWh) is minstens "
            "\u20ac{spread:.2f}/kWh."
        ),
        "plan.export_skipped": (
            "Terugleveren overgeslagen: het duurste uur haalt "
            "\u20ac{best:.3f}/kWh; de spread van \u20ac{actual:.3f}/kWh "
            "(verkoopprijs \u2212 inkoop \u20ac{buy:.3f}/kWh) is minder dan "
            "\u20ac{spread:.2f}/kWh."
        ),
        "plan.pv_note": (
            "PV-prognose levert nog {pv:.1f} kWh voor niets. Dat verlaagt "
            "je inkoop overdag, dus laden we de batterij 's nachts goedkoop vol "
            "in plaats van later duur in te kopen."
        ),
        "plan.export_cap_note": (
            "Ontladen is per dag beperkt tot {cap:.1f} kWh (max "
            "{hours:.1f} uur terugleveren op vol vermogen per dag) "
            "zodat de batterij niet te vroeg leegloopt; er is {avail:.1f} kWh "
            "beschikbaar boven {min_soc:.0f}%."
        ),
        "plan.available_note": (
            "Er is {avail:.1f} kWh beschikbaar om te ontladen boven "
            "{min_soc:.0f}%."
        ),
        "plan.standby_note": (
            "Het huis gebruikt ongeveer {standby:.1f} kW standby; dat "
            "neemt de batterij in ECO-modus zelf voor haar rekening."
        ),
        "plan.profile_note": (
            "De planning gebruikt het gemeten verbruiksprofiel per kwartier: "
            "gemiddeld {load:.2f} kW, ongeveer {kwh:.1f} kWh per dag."
        ),
        "plan.load_note": (
            "Het huisverbruik is weerafhankelijk: {base:.2f} kW basis plus "
            "{coeff:.2f} kW per graad onder {base_temp:.1f} \u00b0C. Met een "
            "gevoelstemperatuur van {feels:.1f} \u00b0C ({degrees:.1f} \u00b0C "
            "onder de drempel) rekent de planning met {load:.2f} kW."
        ),
        "plan.charge_reason": (
            "Goedkoopste {minutes:.0f} min van de komende periode "
            "(gemiddeld \u20ac{avg:.3f}/kWh). Met {power:.0f} kW laad je hier "
            "{kwh:.1f} kWh in de batterij (RTE {rte:.0f}%), incl. huisverbruik {house_kwh:.1f} kWh."
        ),
        "plan.discharge_reason": (
            "Duurste {minutes:.0f} min van {when} "
            "(gemiddeld \u20ac{avg:.3f}/kWh). Met {power:.0f} kW ontlaad je hier "
            "{kwh:.1f} kWh; dat levert ongeveer \u20ac{revenue:.2f} op."
        ),
        "plan.coming_period": "de komende periode",
        "plan.hold_reason": (
            "Batterij vasthouden van {start} tot {stop} met {percent}% "
            "laadvermogen, zodat de {kwh:.1f} kWh die er nu is niet door "
            "zelfverbruik verdwijnt voordat het piekuur van "
            "\u20ac{peak:.3f}/kWh begint."
        ),
        "plan.no_windows": (
            "Geen vensters nodig: de batterij is op doel en er valt niets te "
            "ontladen."
        ),
        "plan.no_windows_target": (
            "Geen vensters nodig: de batterij zit al op het doel en de "
            "teruglever-spread is niet gehaald."
        ),
        "plan.no_windows_selfuse": (
            "Geen vensters nodig: de batterij dekt het huisverbruik in de "
            "algemene modus uit eigen voorraad."
        ),
        "plan.tomorrow_predicted_prices": "Morgen: voorspelde prijzen.",
        "plan.baseline_read": "Basislijn gelezen van omvormer: {windows}",
        "plan.all_windows_off": "alle vensters uit",
        "plan.trust_chosen": "Meest betrouwbare voorspelling: {source}.",
        "plan.trust_chosen_accuracy": "Meest betrouwbare voorspelling: {source} ({accuracy}% nauwkeurig).",
        "plan.trust_none": "Nog geen nauwkeurigheidsgeschiedenis; de geconfigureerde PV-bron wordt gebruikt.",
        "plan.prices_available": "Vandaag: vaste prijzen. Morgen: voorspelde prijzen (beschikbaar).",
        "plan.prices_unavailable": "Vandaag: vaste prijzen. Morgen: prijzen nog niet beschikbaar.",
        # -- activity log / automation ------------------------------------
        "log.auto_eco": (
            "Auto/ECO-modus ingeschakeld: de omvormer staat in ECO en de "
            "automatische herberekening houdt het plan zelf actueel."
        ),
        "log.manual_override": (
            "Handmatige override: automatische herberekening gepauzeerd. De "
            "vensters op de omvormer blijven staan; kies Auto/ECO-modus om de "
            "automatisering te hervatten."
        ),
        "log.remove_schedule": (
            "Schema verwijderd: geen vensters, algemene modus. De batterij dekt "
            "het huisverbruik; kies Auto/ECO-modus om de automatisering te "
            "hervatten."
        ),
        "log.guard": (
            "Automatisering gestopt: laagste celspanning {voltage} mV is onder de "
            "drempel van {threshold} mV. Laad de batterij bij via de SEMS/SolarGo "
            "app en zet de automatisering daarna weer aan."
        ),
        "log.manual_charge": (
            "Handmatig laden: venster {n} laadt nu op {power}%. Start, stop en "
            "dagen blijven ongewijzigd."
        ),
        "log.manual_discharge": (
            "Handmatig ontladen: venster {n} ontlaadt nu op {power}%. Start, stop "
            "en dagen blijven ongewijzigd."
        ),
        "log.manual_off": "Handmatig laden/ontladen gestopt: venster {n} staat uit.",
        "log.replan_changed": "Gewijzigd: {changes}.",
        "log.replan_benefit": "Verwacht voordeel: \u20ac{amount:.2f}.",
        "log.window_change_mode": (
            "venster {n}: {old_mode} {old_power}% \u2192 {new_mode} {new_power}%"
        ),
        "log.window_change_time": (
            "venster {n}: {old_start}\u2013{old_stop} \u2192 "
            "{new_start}\u2013{new_stop}"
        ),
        # -- errors --------------------------------------------------------
        "error.no_entry": "Er is geen Goodwe Time-Of-Use optimiser-configuratie geladen",
        "log.calibration": "Gemeten laad-/ontlaadvermogen opgeslagen voor deze omvormer.",
        "log.calibration_point": "Kalibratie: venstervermogen {percent}%.",
        "error.write": "Kon niet naar de omvormer schrijven: {error}",
        "error.calibration_blocked": "Schrijven naar de omvormer is geblokkeerd; de test kan niet starten.",
        "error.calibration_entity_missing": "Batterijvermogenssensor {entity} is niet beschikbaar.",
        "error.read": "Kon niet van de omvormer lezen: {error}",
        "error.verify": "Kon de schrijfactie niet controleren: {error}",
        "error.window_missing": "Venster {n} is nog niet beschikbaar",
        "error.overlap": "Overlappende vensters: venster {a} en venster {b} op {day}.",
        "error.readback": (
            "De omvormer heeft de wijziging niet overgenomen (teruglezen klopt "
            "niet na {attempts} pogingen). Mogelijk pollt een andere integratie "
            "tegelijk met de dongle."
        ),
        "error.price_entity_missing": "Prijssensor {entity} is niet gevonden",
        "error.price_entity_no_forecast": (
            "Prijssensor {entity} heeft geen bruikbare prijsverwachting "
            "(verwacht een 'prices'-, 'prices_today'- of 'raw_today'-attribuut)"
        ),
        "error.tibber_not_fetched": (
            "De Tibber-prijzen zijn nog niet opgehaald. Controleer of de "
            "Tibber-integratie is ingesteld en probeer het zo opnieuw."
        ),
        "error.tibber_no_values": (
            "De Tibber-prijzen bevatten geen bruikbare waarden"
        ),
    },
    "en": {
        # -- entity names --------------------------------------------------
        "entity.activity_log": "Activity log",
        "entity.min_cell_voltage": "Lowest cell voltage",
        "entity.plan": "Plan",
        "entity.deviation": "Deviation",
        "entity.retries": "Retries",
        "entity.profile": "Consumption profile",
        "entity.trust": "Forecast trust",
        "entity.prices": "Energy prices",
        "entity.eco_mode": "ECO mode",
        "entity.auto_replan": "Auto re-check",
        "entity.block_write": "Block write to inverter",
        "entity.charge_control": "Charge control",
        "entity.charge_calibration_switch": "Battery power test",
        "entity.charge_calibration_button": "Run battery power test",
        "entity.window_power": "Window {n} power",
        "entity.window_days": "Window {n} days",
        "entity.window_start": "Window {n} start",
        "entity.window_stop": "Window {n} stop",
        "entity.read": "Read from inverter",
        "entity.apply": "Apply to inverter",
        "entity.cheapest_hours": "Set cheapest hours",
        "entity.auto_eco": "Auto/ECO mode",
        "entity.manual_override": "Manual override",
        "entity.remove_schedule": "Remove schedule (manual)",
        "entity.manual_charge": "Manual charge",
        "entity.copy_today_to_tomorrow": "Copy today to tomorrow",
        "entity.copy_tomorrow_to_today": "Copy tomorrow to today",
        "entity.manual_discharge": "Manual discharge",
        "entity.battery_chemistry": "Battery chemistry",
        "entity.price_source": "Price source",
        "entity.battery_coupled": "Battery coupling",
        "setting.battery_chemistry.lfp": "LFP (lithium iron phosphate)",
        "setting.battery_chemistry.nmc": "NMC (nickel manganese cobalt)",
        "setting.battery_chemistry.nca": "NCA (nickel cobalt aluminium)",
        "setting.battery_chemistry.lto": "LTO (lithium titanate)",
        "setting.price_source.entsoe": "ENTSO-e / price entity",
        "setting.price_source.tibber": "Tibber",
        "setting.battery_coupled.shared": "Coupled on one connection",
        "setting.battery_coupled.separate": "Separate connections / phases",
        # -- days and modes ------------------------------------------------
        "day.today": "today",
        "day.tomorrow": "tomorrow",
        "day.yesterday": "yesterday",
        "mode.charge": "charging",
        "mode.discharge": "discharging",
        "mode.hold": "holding",
        # -- planner notes -------------------------------------------------
        "plan.no_prices": "No prices available.",
        "plan.no_future_prices": "No future prices available.",
        "plan.summary_empty": "No windows needed.",
        "plan.critical_cell_charge": (
            "Emergency charge: lowest cell voltage {voltage} mV is at/below the "
            "safety threshold ({threshold} mV). Charging is forced and discharge "
            "is blocked until cell voltage recovers."
        ),
        "plan.overview": "Window plan \u2014 {parts}.",
        "plan.overview_day": "{day}: {items}",
        "plan.overview_item": "{verb} {start}\u2013{stop}",
        "plan.skipped_charge": (
            "Overnight charging skipped: the cheapest hours (average "
            "\u20ac{charge:.3f}/kWh) are, once the charge/discharge losses are "
            "counted (RTE {rte:.0f}%), not cheaper than the most expensive hour "
            "(average \u20ac{reference:.3f}/kWh)."
        ),
        "plan.already_target": "The battery is already at the target ({soc:.0f}%).",
        "plan.charge_note": (
            "Battery {soc:.0f}% \u2192 target {target:.0f}%. With the "
            "{standby:.1f} kW the house draws up to and during the charging "
            "hours and the charging losses (RTE {rte:.0f}%), this window "
            "offers about {kwh:.1f} kWh of charging capacity."
        ),
        "plan.no_cheap_hours": (
            "Battery {soc:.0f}%; there are no cheap hours right now to charge "
            "towards the {target:.0f}% target."
        ),
        "plan.charge_worth_it": (
            "Charging is expected to save \u20ac{saving:.2f}: \u20ac{cost:.2f} "
            "instead of \u20ac{baseline:.2f} if the battery is left alone."
        ),
        "plan.charge_not_worth_it": (
            "Charging skipped: with the measured load it would cost "
            "\u20ac{cost:.2f}, no better than \u20ac{baseline:.2f} if the battery "
            "is left alone."
        ),
        "plan.hold_worth_it": (
            "Holding the battery until {stop} is expected to save "
            "\u20ac{saving:.2f}: \u20ac{cost:.2f} instead of \u20ac{baseline:.2f} "
            "if the inverter self-consumes the charge."
        ),
        "plan.morning_peak_charge": (
            "Charging from 00:00 to 06:00 gives the slow last 20% time to "
            "finish; the morning peak (05:00\u201311:00) stays on self "
            "consumption. Continuing is fine because these are still cheap "
            "hours."
        ),
        "plan.battery_cost_note": (
            "The purchase price includes \u20ac{cost:.3f}/kWh for battery "
            "costs. The battery only exports when the spread (selling price "
            "\u2212 purchase price) is at least \u20ac{spread:.2f}/kWh."
        ),
        "plan.export_spread_note": (
            "Export allowed: the most expensive hours reach \u20ac{price:.3f}/kWh; "
            "the spread of \u20ac{actual:.3f}/kWh (selling price \u2212 purchase "
            "\u20ac{buy:.3f}/kWh) is at least \u20ac{spread:.2f}/kWh."
        ),
        "plan.export_skipped": (
            "Export skipped: the most expensive hour reaches \u20ac{best:.3f}/kWh; "
            "the spread of \u20ac{actual:.3f}/kWh (selling price \u2212 purchase "
            "\u20ac{buy:.3f}/kWh) is below \u20ac{spread:.2f}/kWh."
        ),
        "plan.pv_note": (
            "The PV forecast still delivers {pv:.1f} kWh for free. That lowers "
            "what you buy during the day, so we charge the battery cheaply at "
            "night instead of buying expensively later."
        ),
        "plan.export_cap_note": (
            "Discharging is capped at {cap:.1f} kWh per day (at most "
            "{hours:.1f} hours of export at full power per day) so the battery "
            "does not run flat too early; {avail:.1f} kWh is available above "
            "{min_soc:.0f}%."
        ),
        "plan.available_note": (
            "{avail:.1f} kWh is available to discharge above {min_soc:.0f}%."
        ),
        "plan.standby_note": (
            "The house draws about {standby:.1f} kW standby; the battery covers "
            "that itself in ECO mode."
        ),
        "plan.profile_note": (
            "The planner uses the measured quarter-hour consumption profile: "
            "{load:.2f} kW on average, about {kwh:.1f} kWh per day."
        ),
        "plan.load_note": (
            "The house load follows the weather: {base:.2f} kW base plus "
            "{coeff:.2f} kW per degree below {base_temp:.1f} \u00b0C. With a "
            "feels-like temperature of {feels:.1f} \u00b0C ({degrees:.1f} \u00b0C "
            "below the threshold) the planner assumes {load:.2f} kW."
        ),
        "plan.charge_reason": (
            "Cheapest {minutes:.0f} min of the coming period "
            "(average \u20ac{avg:.3f}/kWh). At {power:.0f} kW this charges "
            "{kwh:.1f} kWh into the battery (RTE {rte:.0f}%), incl. house load {house_kwh:.1f} kWh."
        ),
        "plan.discharge_reason": (
            "Most expensive {minutes:.0f} min of {when} "
            "(average \u20ac{avg:.3f}/kWh). At {power:.0f} kW this discharges "
            "{kwh:.1f} kWh; that yields about \u20ac{revenue:.2f}."
        ),
        "plan.coming_period": "the coming period",
        "plan.hold_reason": (
            "Battery held from {start} to {stop} at {percent}% charge power, so "
            "the {kwh:.1f} kWh it holds now does not disappear through "
            "self-consumption before the \u20ac{peak:.3f}/kWh peak hour starts."
        ),
        "plan.no_windows": (
            "No windows needed: the battery is at target and there is nothing to "
            "discharge."
        ),
        "plan.no_windows_target": (
            "No windows needed: the battery is already at target and the export "
            "spread is not met."
        ),
        "plan.no_windows_selfuse": (
            "No windows needed: the battery covers the house load from its own "
            "charge in general mode."
        ),
        "plan.tomorrow_predicted_prices": "Tomorrow: predicted prices.",
        "plan.baseline_read": "Baseline read from inverter: {windows}",
        "plan.all_windows_off": "all windows off",
        "plan.trust_chosen": "Most trusted forecast: {source}.",
        "plan.trust_chosen_accuracy": "Most trusted forecast: {source} ({accuracy}% accuracy).",
        "plan.trust_none": "No forecast accuracy history yet; using the configured PV source.",
        "plan.prices_available": "Today's prices are defined; tomorrow's prices are available but still predicted.",
        "plan.prices_unavailable": "Today's prices are defined; tomorrow's prices are not available yet.",
        # -- activity log / automation ------------------------------------
        "log.auto_eco": (
            "Auto/ECO mode enabled: the inverter runs in ECO and the automatic "
            "re-check keeps the plan up to date on its own."
        ),
        "log.manual_override": (
            "Manual override: automatic re-check paused. The windows on the "
            "inverter stay as they are; pick Auto/ECO mode to resume the "
            "automation."
        ),
        "log.remove_schedule": (
            "Schedule removed: no windows, general mode. The battery covers "
            "the house load; pick Auto/ECO mode to resume the automation."
        ),
        "log.guard": (
            "Automation stopped: the lowest cell voltage {voltage} mV is below "
            "the {threshold} mV threshold. Charge the battery via the SEMS/"
            "SolarGo app and then switch the automation back on."
        ),
        "log.manual_charge": (
            "Manual charge: window {n} charges now at {power}%. Start, stop and "
            "days are unchanged."
        ),
        "log.manual_discharge": (
            "Manual discharge: window {n} discharges now at {power}%. Start, stop "
            "and days are unchanged."
        ),
        "log.manual_off": "Manual charge/discharge stopped: window {n} is off.",
        "log.replan_changed": "Changed: {changes}.",
        "log.replan_benefit": "Expected benefit: \u20ac{amount:.2f}.",
        "log.window_change_mode": (
            "window {n}: {old_mode} {old_power}% \u2192 {new_mode} {new_power}%"
        ),
        "log.window_change_time": (
            "window {n}: {old_start}\u2013{old_stop} \u2192 "
            "{new_start}\u2013{new_stop}"
        ),
        # -- errors --------------------------------------------------------
        "error.no_entry": "No Goodwe Time-Of-Use optimiser entry is loaded",
        "log.calibration": "Measured charge/discharge power stored for this inverter.",
        "log.calibration_point": "Calibration: window power {percent}%.",
        "error.write": "Could not write to the inverter: {error}",
        "error.calibration_blocked": "Writing to the inverter is blocked; the test cannot start.",
        "error.calibration_entity_missing": "Battery power sensor {entity} is not available.",
        "error.read": "Could not read from the inverter: {error}",
        "error.verify": "Could not verify the write: {error}",
        "error.window_missing": "Window {n} is not available yet",
        "error.overlap": "Overlapping windows: window {a} and window {b} on {day}.",
        "error.readback": (
            "The inverter did not accept the change (read-back mismatch after "
            "{attempts} attempts). Another integration may be polling the dongle "
            "at the same time."
        ),
        "error.price_entity_missing": "Price entity {entity} was not found",
        "error.price_entity_no_forecast": (
            "Price entity {entity} does not expose a usable price forecast "
            "(expected a 'prices', 'prices_today' or 'raw_today' attribute)"
        ),
        "error.tibber_not_fetched": (
            "The Tibber prices have not been fetched yet. Check that the Tibber "
            "integration is set up and try again."
        ),
        "error.tibber_no_values": (
            "The Tibber prices contain no usable values"
        ),
    },
    "de": {
        "day.today": "Heute",
        "day.tomorrow": "Morgen",
        "day.yesterday": "Gestern",
        "mode.charge": "Laden",
        "mode.discharge": "Entladen",
        "mode.hold": "Halten",
        "entity.battery_chemistry": "Batteriechemie",
        "entity.battery_coupled": "Batteriekopplung",
        "entity.inverter_rated_kw": "Wechselrichter-Nennleistung (kW @100%)",
        "entity.charge_control_cap_percent": "Nutzbare Lade-/Entladeleistung (%)",
        "entity.export_hours": "Max. Rückeinspeisedauer bei voller Leistung (Std/Tag)",
        "setting.battery_chemistry.lfp": "LFP (Lithium-Eisenphosphat)",
        "setting.battery_chemistry.nmc": "NMC (Nickel-Mangan-Kobalt)",
        "setting.battery_chemistry.nca": "NCA (Nickel-Kobalt-Aluminium)",
        "setting.battery_chemistry.lto": "LTO (Lithium-Titanat)",
        "setting.battery_coupled.shared": "Gekoppelt an einem Anschluss",
        "setting.battery_coupled.separate": "Getrennte Anschlüsse / Phasen",
        "setting.price_source.entsoe": "ENTSO-e / Preis-Entität",
        "setting.price_source.tibber": "Tibber",
    },
}


def resolve_language(value: object) -> str:
    """Normalise a language code to one the catalog knows."""
    code = str(value or "").strip().lower()
    if code.startswith("en"):
        return "en"
    if code.startswith("nl"):
        return "nl"
    if code.startswith("de"):
        return "de"
    return DEFAULT_LANGUAGE


def translate(lang: str, key: str, **params: Any) -> str:
    """Look up ``key`` for ``lang`` and fill in ``params``.

    Falls back to English, then the default language, then the key itself.
    """
    code = resolve_language(lang)
    catalog = CATALOG.get(code, CATALOG[DEFAULT_LANGUAGE])
    template = catalog.get(key)
    if template is None:
        template = CATALOG.get("en", {}).get(key)
    if template is None:
        template = CATALOG[DEFAULT_LANGUAGE].get(key, key)
    if not params:
        return template
    return template.format(**params)


def weekday_name(lang: str, index: int) -> str:
    """The (lower-case where natural) name of weekday ``index`` (Monday = 0)."""
    names = _WEEKDAYS.get(resolve_language(lang), _WEEKDAYS[DEFAULT_LANGUAGE])
    return names[index % 7]


def day_label(lang: str, day: dt.date, today: dt.date) -> str:
    """A short label for ``day`` relative to ``today``.

    The price horizon only spans today and tomorrow, so "today"/"tomorrow" read
    more naturally than a weekday name. Anything further out (or in the past)
    falls back to the weekday.
    """
    delta = (day - today).days
    if delta == 0:
        return translate(lang, "day.today")
    if delta == 1:
        return translate(lang, "day.tomorrow")
    if delta == -1:
        return translate(lang, "day.yesterday")
    return weekday_name(lang, day.weekday())
