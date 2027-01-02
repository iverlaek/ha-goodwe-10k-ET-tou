"""Translations for the text the integration generates itself.

Home Assistant already translates the config/options dialogs through
``strings.json`` and ``translations/<lang>.json``. This module covers the text
the *integration* produces at run time: the planner's reasoning and notes, the
activity-log entries, the entity names and the messages the cards show. The
language is picked when the integration is installed (and can be changed in the
options), so one instance can speak Dutch, English or German.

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
    "de": (
        "Montag",
        "Dienstag",
        "Mittwoch",
        "Donnerstag",
        "Freitag",
        "Samstag",
        "Sonntag",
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
        "setting.price_source.enerprice": "EnerPrice",
        "setting.price_source.jeroen": "Jeroen.nl API",
        "setting.battery_coupled.shared": "Gekoppeld op één aansluiting",
        "setting.battery_coupled.separate": "Gescheiden aansluitingen / fasen",
        # -- days and modes ------------------------------------------------
        "day.today": "vandaag",
        "day.tomorrow": "morgen",
        "day.yesterday": "gisteren",
        "mode.charge": "laden",
        "mode.discharge": "ontladen",
        "mode.hold": "vasthouden",
        "mode.standby": "standby",
        "mode.pause": "pauze",
        "mode.peak_charge": "piektijd laden",
        # -- BMS / cell warning --------------------------------------------
        "bms.warning_title": "BMS-waarschuwing",
        "bms.text": "BMS-waarschuwing: {parts}",
        "bms.code_protection": "BMS-beveiliging (ontlaadlimiet {limit:.0f} A)",
        "bms.code_limit": "BMS verlaagt ontlaadlimiet ({limit:.0f} A)",
        "bms.code_imbalance": "CELL inbalans (spreiding {spread} mV)",
        "bms.code_low": "CEL laag ({voltage} mV)",
        "bms.code_fast_drop": "snelle celdaling ({drop} mV/{minutes} min)",
        "bms.notification_title": "BMS-waarschuwing batterij",
        "bms.notification_message": (
            "{warning}.\n\nBMS-SOC {bms:.0f}% · effectieve SOC {soc:.0f}% · "
            "laagste cel {voltage} mV · spreiding {spread} mV · ontlaadlimiet "
            "{limit:.0f} A.\n\nDe planner behandelt de batterij als bijna leeg. "
            "Wacht met laden tot de prijzen matig zijn, laad daarna langdurig "
            "naar 100% voor BMS-balancering en controleer de cellen als de "
            "onbalans aanhoudt."
        ),
        "bms.cleared": "BMS-waarschuwing opgeheven; celspanning en -balans weer binnen de grenzen.",
        "plan.cell_balance_wait": (
            "Celbeveiliging: batterij op standby tot de prijs onder het "
            "daggemiddelde −10% komt (dagavg €{avg:.3f}/kWh, drempel "
            "€{threshold:.3f}/kWh); laden start om {start} (€{price:.3f}/kWh)."
        ),
        "plan.cell_balance_charge": (
            "Celbeveiliging / BMS-balans: laad naar {soc:.0f}% van {start} tot "
            "{stop} ({hours:.1f} uur, gemiddeld €{avg:.3f}/kWh); daarna 4 uur "
            "vasthouden voor balanceren."
        ),
        "plan.cell_balance_note": (
            "Celbeveiliging: standby tot prijs onder daggemiddelde −10% "
            "(€{threshold:.3f}/kWh); laad daarna van {start} tot {stop} "
            "({hours:.1f} uur, gem. €{avg:.3f}/kWh) naar 100% en houd 4 uur "
            "vast voor BMS-balancering."
        ),
        "plan.cell_balance_hold": (
            "Celbeveiliging: batterij op 100% vasthouden met 1% laden "
            "gedurende 4 uur voor BMS-balancering."
        ),
        "plan.high_price_force_charge": (
            "Piektijdvoorbereiding: prijs {peak:.3f} €/kWh is meer dan 3× het "
            "gepubliceerde gemiddelde ({avg:.3f}, drempel {threshold:.3f}). "
            "Batterij wordt vóór {date} {start} naar {target:.0f}% geladen."
        ),
        "plan.high_price_force_charge_title": "Hoge prijs: batterij geforceerd opladen",
        "plan.high_price_force_charge_cleared": (
            "Piektijd voorbij; de batterijvoorbereiding is niet meer actief."
        ),
        "plan.demo_cell_balance_note": (
            "DEMO celbeveiliging (alsof de waarschuwing gisteren begon): "
            "standby tot onder daggemiddelde −10%, dan laden naar 100% en 4 uur "
            "vasthouden voor BMS-balancering. De omvormer wordt niet gewijzigd."
        ),
        # -- planner notes -------------------------------------------------
        "plan.no_prices": "Geen prijzen beschikbaar.",
        "plan.no_future_prices": "Geen toekomstige prijzen beschikbaar.",
        "plan.summary_empty": "Geen vensters nodig.",
        "plan.critical_cell_charge": (
            "Noodladen: laagste celspanning {voltage} mV is op/onder de "
            "veiligheidsdrempel ({threshold} mV). De batterij wordt opgeladen "
            "en ontladen wordt geblokkeerd tot de celspanning herstelt."
        ),
        "plan.cell_limited_soc": (
            "Celbeveiliging: laagste cel {voltage} mV, spreiding {spread} mV; "
            "BMS-SOC {bms:.0f}% maar planner rekent met lage SOC {soc:.0f}% "
            "(batterij bijna leeg)."
        ),
        "plan.extra_safety_margin": "{base:.0f}+{extra:.0f}% extra safety margin",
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
        "plan.aggressive_note": "Agressieve modus $$: harde SOC-ondergrens {floor:.0f}%, PV eerst, laden/ontladen alleen na RTE, batterijkosten €{wear:.3f}/kWh en export-btw {vat:.0f}% vanaf 2027.",
        "plan.aggressive_charge_reason": "Agressief laden: {minutes:.0f} min gemiddeld €{avg:.3f}/kWh met {power:.0f} kW; ongeveer {kwh:.1f} kWh opgeslagen.",
        "plan.aggressive_discharge_reason": "Agressief ontladen/terugleveren: {minutes:.0f} min gemiddeld €{avg:.3f}/kWh met {power:.0f} kW; {kwh:.1f} kWh, waarvan ±{export:.1f} kWh export.",
        "plan.aggressive_hold_reason": "Agressieve standby: 1% laden om minstens {soc:.0f}% BMS-SOC te bewaren.",
        "plan.aggressive_fallback": "Agressieve modus $$ is niet goedkoper dan A; het huidige A-plan blijft actief.",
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
        "log.extra_safety_margin_raised": (
            "Extra veiligheidsmarge hard verhoogd naar {label} na een "
            "low-voltage celalarm bij {soc:.1f}% SOC (laagste cel {voltage} mV). "
            "Deze waarde blijft bewaard na een herstart en is aan te passen op de instellingenpagina."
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
        "error.jeroen_not_fetched": (
            "De Jeroen.nl-prijzen zijn nog niet opgehaald. Controleer de "
            "Jeroen.nl API-token en probeer het zo opnieuw."
        ),
        "error.jeroen_no_values": (
            "De Jeroen.nl-prijzen bevatten geen bruikbare waarden"
        ),
        'config.calibration_mode.assumed': 'Aangenomen waarden gebruiken (100 W per % tot 70%)',
        'config.calibration_mode.test_now': 'Test nu uitvoeren',
        'config.calibration_mode.test_window': 'Test in een geschikt tijdvenster uitvoeren',
        'config.price_source.enerprice': 'EnerPrice (nl_day_ahead_prices)',
        'config.price_source.entsoe': 'ENTSO-e / prijsentiteit',
        'config.price_source.jeroen': 'Jeroen.nl API',
        'config.price_source.tibber': 'Tibber',
        'entity.net_exporter_2026': 'Netto-exporteur 2026 (geen EB/BTW-teruggave op overschot)',
        'entity.pricing_switchover_date': 'Omschakeldatum nieuwe prijzen/belasting',
        'entity.saldering_end_date': 'Einddatum saldering (legacy)',
        'error.profile_no_keys': 'Geen toepasselijke sleutels gevonden in {name}',
        'error.profile_not_found': 'Profiel niet gevonden: {name} (gezocht in config/goodwe_tou_tariffs/{kind}/)',
        'error.profile_not_mapping': 'Profiel-YAML moet een mapping zijn',
        'log.cell_danger_idle': 'Celgevaar: geforceerde ruststand (CEW-veiligheid)',
        'log.copied_from_today': 'Gekopieerd vanaf vandaag',
        'log.copied_from_tomorrow': 'Gekopieerd vanaf morgen',
        'log.guard_spread': 'Celspread {spread} mV (min {voltage} mV) is te hoog; automatisering gestopt',
        'log.guard_temp_max_high': 'Max. celtemperatuur {temp:.1f}°C ligt boven de waarschuwingszone van 50°C; batterij niet beschikbaar',
        'log.guard_temp_max_low': 'Max. celtemperatuur {temp:.1f}°C ligt onder 0°C; batterij niet beschikbaar',
        'log.guard_temp_min_high': 'Min. celtemperatuur {temp:.1f}°C is te hoog; batterij niet beschikbaar',
        'log.guard_temp_min_low': 'Min. celtemperatuur {temp:.1f}°C ligt onder de waarschuwingszone van 5°C; batterij niet beschikbaar',
        'log.loaded_from_inverter': 'Geladen van omvormer bij opstarten',
        'log.tomorrow_swap_blocked': '23:59-wissel overgeslagen: schrijven is geblokkeerd',
        'log.write_blocked_guard': 'Schrijven geblokkeerd: niets verzonden',
        'plan.budget_note': 'Budget: huisverbruik {load:.1f} kWh = {days} dagen uit verbruiksprofiel (gem. {avg:.1f} kWh/dag) − PV {pv:.1f} kWh = {need:.1f} kWh nodig; batterij boven min {avail:.1f} kWh; geforceerd ontladen {forced:.1f} kWh.',
        'plan.budget_table_title': 'Budgetopbouw huisverbruik:',
        'plan.budget_table_col_day': 'Datum',
        'plan.budget_table_col_load': 'Huisverbruik',
        'plan.budget_table_col_source': 'Profielbron',
        'plan.budget_table_total': 'Totaal',
        'plan.budget_table_summary': '{days} dagen, gem. {avg:.1f} kWh/dag',
        'plan.budget_table_source_matched': 'Historische dag {target:.1f}°C → {source}{near}',
        'plan.budget_table_source_historical': 'Historische dag',
        'plan.budget_table_source_temp': 'Temperatuurprofiel {temp:.1f}°C',
        'plan.budget_table_source_default': 'Fallbackprofiel (huidige {temp:.1f}°C)',
        'plan.budget_table_source_flat': 'Vast verbruiksprofiel',
        'plan.budget_table_source_standby': 'Standby {kw:.1f} kW',
        'plan.bulb_rule_note': 'Gloeilampregel: prijs >4× dagminimum => zelfverbruik door de lamp, extra terugleveren op de piek (100%/70% cap, overige load+20%).',
        'plan.extra_charge_capacity_covered': 'Geen extra middelhoge laadactie: de batterijcapaciteit is vóór piek €{peak:.3f} al gedekt.',
        'plan.extra_charge_moderate': 'Geen extra middelhoge laadactie: de matig goedkope momenten vóór piek €{peak:.3f} zijn na RTE/kosten niet goedkoop genoeg.',
        'plan.extra_charge_no_profitable': 'Geen extra middelhoge laadactie: geen winstgevende momenten binnen 8 uur vóór piek €{peak:.3f}.',
        'plan.extra_charge_note': 'Extra laden: {slots} kwartieren voor piek €{peak:.3f} om het dure venster te dekken.',
        'plan.extra_charge_reason': 'Extra laden {minutes:.0f} min tegen gemiddeld €{avg:.3f} om het dure komende venster te dekken.',
        'plan.full_charge_budget': 'Volledig-laden-budget: {slots} kwartieren op de goedkoopste momenten gekozen om 100% te bereiken.',
        'plan.load_profile_head': 'Verbruiksprofiel',
        'plan.profile_matched_item': '{day}: {target:.1f}°C → {source} ({source_temp:.1f}°C{near})',
        'plan.profile_matched_line': '{head}: {parts}.',
        'plan.profile_matched_summary': ' {head}: {parts}.',
        'plan.profile_nearest': ' dichtstbijzijnde',
        'plan.profile_temp_kwh': ', gem. huisverbruik {kwh:.1f} kWh/dag',
        'plan.profile_temp_line': '{head} {temp:.1f}°C → {bin:.0f}°C (bin): {values}',
        'plan.profile_temp_more': ' (+{count} meer)',
        'plan.profile_temp_none': 'geen',
        'plan.profile_temp_summary': ' Verbruiksschatting: temp {temp:.1f}°C → bin {lo:.0f}..{hi:.0f}°C; {count} dag(en) ({shown}{more}){kwh}.',
        'plan.profile_test_tag': ' (test)',
        'plan.protective_added': 'Beschermend laden: prijspiek >2,5× gemiddelde van 24 laagste ({avg:.3f}) op {day}; opladen naar ≥100% vóór dure uren (blauwe balken, voorspelde SOC {soc:.0f}%).',
        'plan.protective_already': 'Regel voor beschermend laden geactiveerd op {day} (piekprijs >2,5× gemiddelde van 24 laagste {avg:.3f}); voorspelde SOC {soc:.0f}% is al ≥100% vóór de piek.',
        'plan.protective_no_slots': 'Regel voor beschermend laden geactiveerd op {day} (piekprijs >2,5× gemiddelde van 24 laagste {avg:.3f}); geen beschikbare momenten vóór de piek om naar 100% te laden (voorspelde SOC {soc:.0f}%).',
        'plan.protective_reason': 'Beschermend laden {minutes:.0f} min tegen gemiddeld €{avg:.3f} om ≥95% te bereiken vóór prijspiek (>2,5× gemiddelde van 24 laagste prijzen van de dag).',
        'plan.self_consumption_mode': '24 uur zelfverbruikmodus',
        'plan.standby_charge_note': 'Standby 1% laden: minimum SOC {soc:.0f}% bereikt; de batterij wordt op de minimumreserve gehouden en het net levert het huisverbruik.',
        'plan.standby_reason': 'Standby: 1% laden om minimum SOC {soc:.0f}% te handhaven; net levert huisverbruik, batterij ontlaadt niet verder.',
        'plan.pause_reason': 'Pauze: 1% laden om de batterij te behouden voor de piektijd; het net levert het huisverbruik.',
        'plan.peak_charge_reason': 'Piektijdvoorbereiding: batterij laden naar 100% op de goedkoopste beschikbare momenten vóór de piek, zodat op de piektijden geen stroom van het net nodig is.',
        'plan.tomorrow_staged_plan': 'Morgen: voorlopig plan',
        'sensor.battery_discharge_note': 'Maand/jaar berekend uit recorderstatistieken van de dagelijkse GoodWe-ontlaadteller.',
        'setting.battery_capacity_kwh': 'Capaciteit per batterij',
        'setting.battery_charge_kw': 'Max. laadvermogen per batterij',
        'setting.battery_cost': 'Batterijkosten',
        'setting.battery_count': 'Aantal batterijen',
        'setting.battery_discharge_kw': 'Max. ontlaadvermogen per batterij',
        'setting.battery_phases': 'Aantal fasen',
        'setting.calibration_cap_percent': 'Bruikbaar omvormervermogen laden/ontladen (%)',
        'setting.energy_tax_next_year_per_kwh': 'Energiebelasting nieuw',
        'setting.energy_tax_this_year_per_kwh': 'Energiebelasting huidig',
        'setting.export_fee_next_year_per_kwh': 'Exportopslag (nieuw)',
        'setting.export_fee_per_kwh': 'Exportopslag',
        'setting.export_hours': 'Max. terugleverduur op vol vermogen (uur/dag)',
        'setting.export_min_spread': 'Minimale export-spread',
        'setting.fixed_price_kwh': 'Kleurgrens grafiekprijs',
        'setting.grid_limit_kw': 'Aansluitlimiet net (kW)',
        'setting.import_fee_next_year_per_kwh': 'Inkoopopslag import (nieuw)',
        'setting.import_fee_per_kwh': 'Inkoopopslag import',
        'setting.inverter_charge_kw': 'Max. laadvermogen omvormer',
        'setting.inverter_count': 'Aantal omvormers',
        'setting.inverter_discharge_kw': 'Max. ontlaadvermogen omvormer',
        'setting.inverter_rated_kw': 'Omvormer vermogen (kW, 100%)',
        'setting.kw_per_percent': 'kW per 1% venstervermogen',
        'setting.network_monthly_eur': 'Netwerkkosten per maand',
        'setting.network_monthly_next_year_eur': 'Netwerkkosten per maand (nieuw)',
        'setting.post_saldering_export_adjustment_per_kwh': 'Exportcorrectie na saldering',
        'setting.profile_days': 'Dagen historie profielen (0=onbeperkt)',
        'setting.rte': 'Batterijrendement (RTE)',
        'setting.sell_fee_next_year_per_kwh': 'Terugleverfee (nieuw)',
        'setting.sell_fee_per_kwh': 'Terugleverfee',
        'setting.supplier_monthly_eur': 'Leverancierskosten per maand',
        'setting.supplier_monthly_next_year_eur': 'Leverancierskosten per maand (nieuw)',
        'setting.systembeheer_per_day_eur': 'Systeembeheerkosten per dag',
        'setting.vaste_levering_per_month_eur': 'Vaste leveringskosten per maand',
        'setting.vat_percent': 'BTW op energiebelasting (%)',
        'setting.vermindering_eb_per_day_eur': 'Vermindering energiebelasting per dag',
        'unit.days': 'dagen',
        'unit.eur_per_day': '€/dag',
        'unit.eur_per_month': '€/maand',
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
        "setting.price_source.enerprice": "EnerPrice",
        "setting.price_source.jeroen": "Jeroen.nl API",
        "setting.battery_coupled.shared": "Coupled on one connection",
        "setting.battery_coupled.separate": "Separate connections / phases",
        # -- days and modes ------------------------------------------------
        "day.today": "today",
        "day.tomorrow": "tomorrow",
        "day.yesterday": "yesterday",
        "mode.charge": "charging",
        "mode.discharge": "discharging",
        "mode.hold": "holding",
        "mode.standby": "standby",
        "mode.pause": "pause",
        "mode.peak_charge": "peak charging",
        # -- BMS / cell warning --------------------------------------------
        "bms.warning_title": "BMS warning",
        "bms.text": "BMS warning: {parts}",
        "bms.code_protection": "BMS protection (discharge limit {limit:.0f} A)",
        "bms.code_limit": "BMS derated discharge limit ({limit:.0f} A)",
        "bms.code_imbalance": "CELL imbalance (spread {spread} mV)",
        "bms.code_low": "CELL low ({voltage} mV)",
        "bms.code_fast_drop": "fast cell drop ({drop} mV/{minutes} min)",
        "bms.notification_title": "Battery BMS warning",
        "bms.notification_message": (
            "{warning}.\n\nBMS SOC {bms:.0f}% · effective SOC {soc:.0f}% · "
            "lowest cell {voltage} mV · spread {spread} mV · discharge limit "
            "{limit:.0f} A.\n\nThe planner treats the battery as nearly empty. "
            "Wait for moderate prices, then charge continuously to 100% for BMS "
            "balancing and inspect the cells if the imbalance persists."
        ),
        "bms.cleared": "BMS warning cleared; cell voltage and balance are back within limits.",
        "plan.cell_balance_wait": (
            "Cell protection: battery on standby until the price drops below "
            "day-average −10% (day avg €{avg:.3f}/kWh, threshold "
            "€{threshold:.3f}/kWh); charging starts at {start} "
            "(€{price:.3f}/kWh)."
        ),
        "plan.cell_balance_charge": (
            "Cell protection / BMS balance: charge to {soc:.0f}% from {start} to "
            "{stop} ({hours:.1f} h, average €{avg:.3f}/kWh); then hold 4 hours "
            "for balancing."
        ),
        "plan.cell_balance_note": (
            "Cell protection: standby until price below day-average −10% "
            "(€{threshold:.3f}/kWh); charge from {start} to {stop} "
            "({hours:.1f} h, avg €{avg:.3f}/kWh) to 100%, then hold 4 hours "
            "for BMS balancing."
        ),
        "plan.cell_balance_hold": (
            "Cell protection: hold the battery at 100% with 1% charge for "
            "4 hours for BMS balancing."
        ),
        "plan.high_price_force_charge": (
            "Peak preparation: price {peak:.3f} EUR/kWh is more than 3x the "
            "published average ({avg:.3f}, threshold {threshold:.3f}). Battery "
            "is charged to {target:.0f}% before {date} {start}."
        ),
        "plan.high_price_force_charge_title": "High price: forced battery charge",
        "plan.high_price_force_charge_cleared": (
            "Peak time passed; battery preparation is no longer active."
        ),
        "plan.demo_cell_balance_note": (
            "DEMO cell protection (as if the warning started yesterday): "
            "standby until below day-average −10%, then charge to 100% and hold "
            "4 hours for BMS balancing. The inverter is not changed."
        ),
        # -- planner notes -------------------------------------------------
        "plan.no_prices": "No prices available.",
        "plan.no_future_prices": "No future prices available.",
        "plan.summary_empty": "No windows needed.",
        "plan.critical_cell_charge": (
            "Emergency charge: lowest cell voltage {voltage} mV is at/below the "
            "safety threshold ({threshold} mV). Charging is forced and discharge "
            "is blocked until cell voltage recovers."
        ),
        "plan.cell_limited_soc": (
            "Cell protection: lowest cell {voltage} mV, spread {spread} mV; "
            "BMS SOC {bms:.0f}% but planner uses low SOC {soc:.0f}% "
            "(battery nearly empty)."
        ),
        "plan.extra_safety_margin": "{base:.0f}+{extra:.0f}% extra safety margin",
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
        "plan.aggressive_note": "Aggressive mode $$: hard SOC floor {floor:.0f}%, PV first, charge/discharge only after RTE, battery wear €{wear:.3f}/kWh and export VAT {vat:.0f}% from 2027.",
        "plan.aggressive_charge_reason": "Aggressive charge: {minutes:.0f} min at average €{avg:.3f}/kWh with {power:.0f} kW; about {kwh:.1f} kWh stored.",
        "plan.aggressive_discharge_reason": "Aggressive discharge/export: {minutes:.0f} min at average €{avg:.3f}/kWh with {power:.0f} kW; {kwh:.1f} kWh, of which about {export:.1f} kWh exported.",
        "plan.aggressive_hold_reason": "Aggressive standby: 1% charge to hold at least {soc:.0f}% BMS SOC.",
        "plan.aggressive_fallback": "Aggressive mode $$ is not cheaper than A; the current A plan remains active.",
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
        "log.extra_safety_margin_raised": (
            "Extra safety margin hard-raised to {label} after a low-voltage cell "
            "alarm at {soc:.1f}% SOC (lowest cell {voltage} mV). This value "
            "persists across restarts and can be edited on the settings page."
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
        "error.jeroen_not_fetched": (
            "The Jeroen.nl prices have not been fetched yet. Check the "
            "Jeroen.nl API token and try again."
        ),
        "error.jeroen_no_values": (
            "The Jeroen.nl prices contain no usable values"
        ),
        'config.calibration_mode.assumed': 'Use assumed values (100 W per % up to 70%)',
        'config.calibration_mode.test_now': 'Run the test now',
        'config.calibration_mode.test_window': 'Run the test in an appropriate time window',
        'config.price_source.enerprice': 'EnerPrice (nl_day_ahead_prices)',
        'config.price_source.entsoe': 'ENTSO-e / price entity',
        'config.price_source.jeroen': 'Jeroen.nl API',
        'config.price_source.tibber': 'Tibber',
        'entity.net_exporter_2026': 'Net exporter 2026 (no energy tax/VAT refund on surplus)',
        'entity.pricing_switchover_date': 'Switchover date for new prices/taxes',
        'entity.saldering_end_date': 'Saldering end date (legacy)',
        'error.profile_no_keys': 'No applicable keys found in {name}',
        'error.profile_not_found': 'Profile not found: {name} (looked in config/goodwe_tou_tariffs/{kind}/)',
        'error.profile_not_mapping': 'Profile YAML must be a mapping',
        'log.cell_danger_idle': 'Cell danger: forced idle (CEW-style safety)',
        'log.copied_from_today': 'Copied from today',
        'log.copied_from_tomorrow': 'Copied from tomorrow',
        'log.guard_spread': 'Battery cell spread {spread}mV (min {voltage}mV) is high; stopping automation',
        'log.guard_temp_max_high': 'Battery max cell temp {temp:.1f}°C is above 50°C warning zone; battery unavailable',
        'log.guard_temp_max_low': 'Battery max cell temp {temp:.1f}°C is below 0°C; battery unavailable',
        'log.guard_temp_min_high': 'Battery min cell temp {temp:.1f}°C is too high; battery unavailable',
        'log.guard_temp_min_low': 'Battery min cell temp {temp:.1f}°C is below 5°C warning zone; battery unavailable',
        'log.loaded_from_inverter': 'Loaded from inverter on startup',
        'log.tomorrow_swap_blocked': '23:59 swap skipped: write is blocked',
        'log.write_blocked_guard': 'Write blocked: nothing sent',
        'plan.budget_note': 'Budget: house load {load:.1f} kWh = {days} days from the consumption profile (avg. {avg:.1f} kWh/day) − PV {pv:.1f} kWh = {need:.1f} kWh required; battery above min {avail:.1f} kWh; forced discharge {forced:.1f} kWh.',
        'plan.budget_table_title': 'House-load budget breakdown:',
        'plan.budget_table_col_day': 'Date',
        'plan.budget_table_col_load': 'House load',
        'plan.budget_table_col_source': 'Profile source',
        'plan.budget_table_total': 'Total',
        'plan.budget_table_summary': '{days} days, avg. {avg:.1f} kWh/day',
        'plan.budget_table_source_matched': 'Historical day {target:.1f}°C → {source}{near}',
        'plan.budget_table_source_historical': 'Historical day',
        'plan.budget_table_source_temp': 'Temperature profile {temp:.1f}°C',
        'plan.budget_table_source_default': 'Fallback profile (current {temp:.1f}°C)',
        'plan.budget_table_source_flat': 'Fixed consumption profile',
        'plan.budget_table_source_standby': 'Standby {kw:.1f} kW',
        'plan.bulb_rule_note': 'Bulb rule: price >4x day low => self-consumption through bulb, export extra at peak (100%/70% cap, others load+20%).',
        'plan.extra_charge_capacity_covered': 'No extra mid-price charge: battery capacity already covered before peak €{peak:.3f}.',
        'plan.extra_charge_moderate': 'No extra mid-price charge: moderate slots before peak €{peak:.3f} are not cheap enough after RTE/cost.',
        'plan.extra_charge_no_profitable': 'No extra mid-price charge: no profitable slots within 8h before peak €{peak:.3f}.',
        'plan.extra_charge_note': 'Extra charge: {slots} slots before peak €{peak:.3f} to cover the expensive window.',
        'plan.extra_charge_reason': 'Extra charge {minutes:.0f} min at {avg:.3f} avg to cover expensive upcoming window.',
        'plan.full_charge_budget': 'Full-charge budget: {slots} quarter hours chosen at the cheapest available moments to reach 100%.',
        'plan.load_profile_head': 'Load profile',
        'plan.profile_matched_item': '{day}: {target:.1f}°C → {source} ({source_temp:.1f}°C{near})',
        'plan.profile_matched_line': '{head}: {parts}.',
        'plan.profile_matched_summary': ' {head}: {parts}.',
        'plan.profile_nearest': ' nearest',
        'plan.profile_temp_kwh': ', avg house use {kwh:.1f} kWh/day',
        'plan.profile_temp_line': '{head} {temp:.1f}°C → {bin:.0f}°C (bin): {values}',
        'plan.profile_temp_more': ' (+{count} more)',
        'plan.profile_temp_none': 'none',
        'plan.profile_temp_summary': ' Consumption estimate: temp {temp:.1f}°C → bin {lo:.0f}..{hi:.0f}°C; {count} day(s) ({shown}{more}){kwh}.',
        'plan.profile_test_tag': ' (test)',
        'plan.protective_added': 'Protective charge: price spike >2.5x avg of 24 lowest ({avg:.3f}) on {day}; topping to ≥100% before expensive hours (blue slots, predicted SOC {soc:.0f}%).',
        'plan.protective_already': 'Protective charge rule triggered on {day} (peak price >2.5x avg of 24 lowest {avg:.3f}); predicted SOC {soc:.0f}% already ≥100% before peak.',
        'plan.protective_no_slots': 'Protective charge rule triggered on {day} (peak price >2.5x avg of 24 lowest {avg:.3f}); no available slots before peak to top to 100% (predicted SOC {soc:.0f}%).',
        'plan.protective_reason': 'Protective charge {minutes:.0f} min at {avg:.3f} avg to reach ≥95% before price spike (>2.5x avg of 24 lowest prices of day).',
        'plan.self_consumption_mode': '24 hour self consumption mode',
        'plan.standby_charge_note': 'Standby 1% charge: minimum SOC {soc:.0f}% reached; the battery is held at its minimum reserve and the grid supplies the house load.',
        'plan.standby_reason': 'Standby: 1% charge to hold minimum SOC {soc:.0f}%; grid supplies house load, battery does not discharge further.',
        'plan.pause_reason': 'Pause: 1% charge to hold the battery for the peak time; the grid supplies the house load.',
        'plan.peak_charge_reason': 'Peak preparation: charge the battery to 100% at the cheapest available moments before the peak, so no grid power is needed during peak times.',
        'plan.tomorrow_staged_plan': "Tomorrow's staged plan",
        'sensor.battery_discharge_note': 'Month/year computed from recorder statistics of the GoodWe daily discharge counter.',
        'setting.battery_capacity_kwh': 'Capacity per battery',
        'setting.battery_charge_kw': 'Max charge power per battery',
        'setting.battery_cost': 'Battery cost',
        'setting.battery_count': 'Number of batteries',
        'setting.battery_discharge_kw': 'Max discharge power per battery',
        'setting.battery_phases': 'Number of phases',
        'setting.calibration_cap_percent': 'Usable inverter charge/discharge power (%)',
        'setting.energy_tax_next_year_per_kwh': 'Energy tax new',
        'setting.energy_tax_this_year_per_kwh': 'Energy tax current',
        'setting.export_fee_next_year_per_kwh': 'Export surcharge (new)',
        'setting.export_fee_per_kwh': 'Export surcharge',
        'setting.export_hours': 'Max export duration at full power (hours/day)',
        'setting.export_min_spread': 'Minimum export spread',
        'setting.fixed_price_kwh': 'Chart price colour threshold',
        'setting.grid_limit_kw': 'Grid connection limit (kW)',
        'setting.import_fee_next_year_per_kwh': 'Import surcharge (new)',
        'setting.import_fee_per_kwh': 'Import surcharge',
        'setting.inverter_charge_kw': 'Max inverter charge power',
        'setting.inverter_count': 'Number of inverters',
        'setting.inverter_discharge_kw': 'Max inverter discharge power',
        'setting.inverter_rated_kw': 'Inverter rated power (kW, 100%)',
        'setting.kw_per_percent': 'kW per 1% window power',
        'setting.network_monthly_eur': 'Network cost per month',
        'setting.network_monthly_next_year_eur': 'Network cost per month (new)',
        'setting.post_saldering_export_adjustment_per_kwh': 'Export adjustment after saldering',
        'setting.profile_days': 'Profile history days (0 = unlimited)',
        'setting.rte': 'Battery round-trip efficiency (RTE)',
        'setting.sell_fee_next_year_per_kwh': 'Sell fee (new)',
        'setting.sell_fee_per_kwh': 'Sell fee',
        'setting.supplier_monthly_eur': 'Supplier cost per month',
        'setting.supplier_monthly_next_year_eur': 'Supplier cost per month (new)',
        'setting.systembeheer_per_day_eur': 'System operation cost per day',
        'setting.vaste_levering_per_month_eur': 'Fixed supply cost per month',
        'setting.vat_percent': 'VAT on energy tax (%)',
        'setting.vermindering_eb_per_day_eur': 'Energy tax reduction per day',
        'unit.days': 'days',
        'unit.eur_per_day': '€/day',
        'unit.eur_per_month': '€/month',
    },
    "de": {
        'config.calibration_mode.assumed': 'Angenommene Werte verwenden (100 W pro % bis 70%)',
        'config.calibration_mode.test_now': 'Test jetzt ausführen',
        'config.calibration_mode.test_window': 'Test in einem geeigneten Zeitfenster ausführen',
        'config.price_source.enerprice': 'EnerPrice (nl_day_ahead_prices)',
        'config.price_source.entsoe': 'ENTSO-e / Preis-Entität',
        'config.price_source.jeroen': 'Jeroen.nl API',
        'config.price_source.tibber': 'Tibber',
        'day.today': 'heute',
        'day.tomorrow': 'morgen',
        'day.yesterday': 'gestern',
        'entity.activity_log': 'Aktivitätsprotokoll',
        'entity.apply': 'Auf Wechselrichter anwenden',
        'entity.auto_eco': 'Auto/ECO-Modus',
        'entity.auto_replan': 'Automatische Neuberechnung',
        'entity.battery_chemistry': 'Batteriechemie',
        'entity.battery_coupled': 'Batteriekopplung',
        'entity.block_write': 'Schreiben an Wechselrichter sperren',
        'entity.charge_calibration_button': 'Batterieleistungstest ausführen',
        'entity.charge_calibration_switch': 'Batterieleistung testen',
        'entity.charge_control': 'Laderegelung',
        'entity.cheapest_hours': 'Günstigste Stunden berechnen',
        'entity.copy_today_to_tomorrow': 'Heute nach morgen kopieren',
        'entity.copy_tomorrow_to_today': 'Morgen nach heute kopieren',
        'entity.deviation': 'Abweichung',
        'entity.eco_mode': 'ECO-Modus',
        'entity.manual_charge': 'Manuell laden',
        'entity.manual_discharge': 'Manuell entladen',
        'entity.manual_override': 'Manuelle Übersteuerung',
        'entity.min_cell_voltage': 'Niedrigste Zellspannung',
        'entity.net_exporter_2026': 'Netto-Einspeiser 2026 (keine Erstattung von Energiesteuer/MwSt. auf Überschuss)',
        'entity.plan': 'Plan',
        'entity.price_source': 'Preisquelle',
        'entity.prices': 'Strompreise',
        'entity.pricing_switchover_date': 'Umstellungsdatum für neue Preise/Steuern',
        'entity.profile': 'Verbrauchsprofil',
        'entity.read': 'Vom Wechselrichter lesen',
        'entity.remove_schedule': 'Zeitplan entfernen (manuell)',
        'entity.retries': 'Wiederholungen',
        'entity.saldering_end_date': 'Enddatum Saldierung (Alt)',
        'entity.trust': 'Prognosevertrauen',
        'entity.window_days': 'Fenster {n} Tage',
        'entity.window_power': 'Fenster {n} Leistung',
        'entity.window_start': 'Fenster {n} Start',
        'entity.window_stop': 'Fenster {n} Ende',
        'error.calibration_blocked': 'Schreiben an den Wechselrichter ist blockiert; der Test kann nicht starten.',
        'error.calibration_entity_missing': 'Batterieleistungssensor {entity} ist nicht verfügbar.',
        'error.jeroen_no_values': 'Die Jeroen.nl-Preise enthalten keine nutzbaren Werte',
        'error.jeroen_not_fetched': 'Die Jeroen.nl-Preise wurden noch nicht abgerufen. Jeroen.nl-API-Token prüfen und erneut versuchen.',
        'error.no_entry': 'Es ist keine Goodwe Time-of-Use-Optimierer-Konfiguration geladen',
        'error.overlap': 'Überlappende Fenster: Fenster {a} und Fenster {b} am {day}.',
        'error.price_entity_missing': 'Preis-Entität {entity} wurde nicht gefunden',
        'error.price_entity_no_forecast': "Preis-Entität {entity} liefert keine nutzbare Preisprognose (erwartet wird ein Attribut 'prices', 'prices_today' oder 'raw_today')",
        'error.profile_no_keys': 'Keine passenden Schlüssel in {name} gefunden',
        'error.profile_not_found': 'Profil nicht gefunden: {name} (gesucht in config/goodwe_tou_tariffs/{kind}/)',
        'error.profile_not_mapping': 'Profil-YAML muss eine Zuordnung (Mapping) sein',
        'error.read': 'Lesen vom Wechselrichter fehlgeschlagen: {error}',
        'error.readback': 'Der Wechselrichter hat die Änderung nicht übernommen (Rückleseprüfung nach {attempts} Versuchen fehlgeschlagen). Möglicherweise fragt eine andere Integration gleichzeitig den Dongle ab.',
        'error.tibber_no_values': 'Die Tibber-Preise enthalten keine nutzbaren Werte',
        'error.tibber_not_fetched': 'Die Tibber-Preise wurden noch nicht abgerufen. Prüfen, ob die Tibber-Integration eingerichtet ist, und erneut versuchen.',
        'error.verify': 'Schreibvorgang konnte nicht überprüft werden: {error}',
        'error.window_missing': 'Fenster {n} ist noch nicht verfügbar',
        'error.write': 'Schreiben an den Wechselrichter fehlgeschlagen: {error}',
        'log.auto_eco': 'Auto/ECO-Modus aktiviert: Der Wechselrichter läuft in ECO und die automatische Neuberechnung hält den Plan selbst aktuell.',
        'log.calibration': 'Gemessene Lade-/Entladeleistung für diesen Wechselrichter gespeichert.',
        'log.calibration_point': 'Kalibrierung: Fensterleistung {percent}%.',
        'log.cell_danger_idle': 'Zellgefahr: erzwungener Leerlauf (CEW-Sicherheit)',
        'log.copied_from_today': 'Von heute kopiert',
        'log.copied_from_tomorrow': 'Von morgen kopiert',
        'log.guard': 'Automatisierung gestoppt: niedrigste Zellspannung {voltage} mV liegt unter dem Grenzwert von {threshold} mV. Batterie über die SEMS/SolarGo-App laden und die Automatisierung danach wieder einschalten.',
        'log.extra_safety_margin_raised': 'Extra-Sicherheitsmarge dauerhaft auf {label} erhöht nach einem Niederspannungs-Zellalarm bei {soc:.1f}% SOC (niedrigste Zelle {voltage} mV). Der Wert bleibt nach einem Neustart erhalten und kann auf der Einstellungsseite angepasst werden.',
        'log.guard_spread': 'Zellspannungsdifferenz {spread} mV (Min. {voltage} mV) ist hoch; Automatisierung gestoppt',
        'log.guard_temp_max_high': 'Max. Zelltemperatur {temp:.1f}°C liegt über der Warnzone von 50°C; Batterie nicht verfügbar',
        'log.guard_temp_max_low': 'Max. Zelltemperatur {temp:.1f}°C liegt unter 0°C; Batterie nicht verfügbar',
        'log.guard_temp_min_high': 'Mindest-Zelltemperatur {temp:.1f}°C ist zu hoch; Batterie nicht verfügbar',
        'log.guard_temp_min_low': 'Mindest-Zelltemperatur {temp:.1f}°C liegt unter der Warnzone von 5°C; Batterie nicht verfügbar',
        'log.loaded_from_inverter': 'Beim Start vom Wechselrichter geladen',
        'log.manual_charge': 'Manuell laden: Fenster {n} lädt jetzt mit {power}%. Start, Ende und Tage bleiben unverändert.',
        'log.manual_discharge': 'Manuell entladen: Fenster {n} entlädt jetzt mit {power}%. Start, Ende und Tage bleiben unverändert.',
        'log.manual_off': 'Manuelles Laden/Entladen gestoppt: Fenster {n} ist aus.',
        'log.manual_override': 'Manuelle Übersteuerung: automatische Neuberechnung pausiert. Die Fenster am Wechselrichter bleiben unverändert; Auto/ECO-Modus wählen, um die Automatisierung fortzusetzen.',
        'log.remove_schedule': 'Zeitplan entfernt: keine Fenster, Allgemeinmodus. Die Batterie deckt den Hausverbrauch; Auto/ECO-Modus wählen, um die Automatisierung fortzusetzen.',
        'log.replan_benefit': 'Erwarteter Vorteil: €{amount:.2f}.',
        'log.replan_changed': 'Geändert: {changes}.',
        'log.tomorrow_swap_blocked': '23:59-Wechsel übersprungen: Schreiben ist blockiert',
        'log.window_change_mode': 'Fenster {n}: {old_mode} {old_power}% → {new_mode} {new_power}%',
        'log.window_change_time': 'Fenster {n}: {old_start}–{old_stop} → {new_start}–{new_stop}',
        'log.write_blocked_guard': 'Schreiben blockiert: nichts gesendet',
        'mode.charge': 'laden',
        'mode.discharge': 'entladen',
        'mode.hold': 'halten',
        'mode.standby': 'Standby',
        'plan.all_windows_off': 'alle Fenster aus',
        'plan.already_target': 'Die Batterie ist bereits auf dem Zielwert ({soc:.0f}%).',
        'plan.available_note': 'Über {min_soc:.0f}% sind {avail:.1f} kWh zum Entladen verfügbar.',
        'plan.baseline_read': 'Basis vom Wechselrichter gelesen: {windows}',
        'plan.battery_cost_note': 'Im Einkaufspreis sind €{cost:.3f}/kWh Batteriekosten enthalten. Die Batterie speist nur ein, wenn die Differenz (Verkaufspreis − Einkaufspreis) mindestens €{spread:.2f}/kWh beträgt.',
        'plan.budget_note': 'Budget: Hausverbrauch {load:.1f} kWh = {days} Tage aus dem Verbrauchsprofil (Ø {avg:.1f} kWh/Tag) − PV {pv:.1f} kWh = {need:.1f} kWh benötigt; Batterie über Min. {avail:.1f} kWh; erzwungenes Entladen {forced:.1f} kWh.',
        'plan.budget_table_title': 'Aufschlüsselung Hausverbrauch:',
        'plan.budget_table_col_day': 'Datum',
        'plan.budget_table_col_load': 'Hausverbrauch',
        'plan.budget_table_col_source': 'Profilquelle',
        'plan.budget_table_total': 'Gesamt',
        'plan.budget_table_summary': '{days} Tage, Ø {avg:.1f} kWh/Tag',
        'plan.budget_table_source_matched': 'Historischer Tag {target:.1f}°C → {source}{near}',
        'plan.budget_table_source_historical': 'Historischer Tag',
        'plan.budget_table_source_temp': 'Temperaturprofil {temp:.1f}°C',
        'plan.budget_table_source_default': 'Fallback-Profil (aktuell {temp:.1f}°C)',
        'plan.budget_table_source_flat': 'Festes Verbrauchsprofil',
        'plan.budget_table_source_standby': 'Standby {kw:.1f} kW',
        'plan.bulb_rule_note': 'Glühbirnen-Regel: Preis >4× Tagesminimum => Eigenverbrauch über Lampe, Überschuss zur Spitze einspeisen (100%/70%-Cap, übrige Last+20%).',
        'plan.charge_not_worth_it': 'Laden übersprungen: Mit dem gemessenen Verbrauch würde es €{cost:.2f} kosten, nicht besser als €{baseline:.2f} ohne Laden.',
        'plan.charge_note': 'Batterie {soc:.0f}% → Ziel {target:.0f}%. Mit dem Verbrauch von {standby:.1f} kW bis und während der Ladestunden und den Ladeverlusten (RTE {rte:.0f}%) bietet dieses Fenster etwa {kwh:.1f} kWh Ladekapazität.',
        'plan.charge_reason': 'Günstigste {minutes:.0f} Min. des kommenden Zeitraums (Durchschnitt €{avg:.3f}/kWh). Mit {power:.0f} kW werden hier {kwh:.1f} kWh in die Batterie geladen (RTE {rte:.0f}%), inkl. Hausverbrauch {house_kwh:.1f} kWh.',
        'plan.charge_worth_it': 'Laden spart voraussichtlich €{saving:.2f}: €{cost:.2f} statt €{baseline:.2f}, wenn die Batterie in Ruhe gelassen wird.',
        'plan.coming_period': 'im kommenden Zeitraum',
        'plan.critical_cell_charge': 'Notladen: niedrigste Zellspannung {voltage} mV liegt auf/unter dem Sicherheitsgrenzwert ({threshold} mV). Laden wird erzwungen und Entladen blockiert, bis sich die Zellspannung erholt.',
        'plan.cell_limited_soc': 'Zellschutz: niedrigste Zelle {voltage} mV, Spread {spread} mV; BMS-SOC {bms:.0f}%, aber Planer rechnet mit niedrigem SOC {soc:.0f}% (Batterie fast leer).',
        'plan.extra_safety_margin': '{base:.0f}+{extra:.0f}% extra safety margin',
        'plan.discharge_reason': 'Teuerste {minutes:.0f} Min. von {when} (Durchschnitt €{avg:.3f}/kWh). Mit {power:.0f} kW werden hier {kwh:.1f} kWh entladen; das bringt etwa €{revenue:.2f}.',
        'plan.export_cap_note': 'Entladen ist auf {cap:.1f} kWh pro Tag begrenzt (max. {hours:.1f} Stunden Einspeisung bei Volllast pro Tag), damit die Batterie nicht zu früh leerläuft; über {min_soc:.0f}% sind {avail:.1f} kWh verfügbar.',
        'plan.export_skipped': 'Einspeisung übersprungen: Die teuerste Stunde erreicht €{best:.3f}/kWh; die Differenz von €{actual:.3f}/kWh (Verkaufspreis − Einkauf €{buy:.3f}/kWh) liegt unter €{spread:.2f}/kWh.',
        'plan.export_spread_note': 'Einspeisung erlaubt: Die teuersten Stunden erreichen €{price:.3f}/kWh; die Differenz von €{actual:.3f}/kWh (Verkaufspreis − Einkauf €{buy:.3f}/kWh) beträgt mindestens €{spread:.2f}/kWh.',
        'plan.extra_charge_capacity_covered': 'Kein zusätzliches Mittellast-Laden: Batteriekapazität vor Spitze €{peak:.3f} bereits gedeckt.',
        'plan.extra_charge_moderate': 'Kein zusätzliches Mittellast-Laden: mäßig günstige Zeiten vor Spitze €{peak:.3f} sind nach RTE/Kosten nicht günstig genug.',
        'plan.extra_charge_no_profitable': 'Kein zusätzliches Mittellast-Laden: keine lohnenden Zeiten innerhalb von 8 Std. vor Spitze €{peak:.3f}.',
        'plan.extra_charge_note': 'Zusatzladen: {slots} Viertelstunden vor Spitze €{peak:.3f} zum Abdecken des teuren Fensters.',
        'plan.extra_charge_reason': 'Zusatzladen {minutes:.0f} Min. bei durchschn. €{avg:.3f} zum Abdecken des teuren kommenden Fensters.',
        'plan.full_charge_budget': 'Vollade-Budget: {slots} Viertelstunden zu den günstigsten verfügbaren Zeiten gewählt, um 100% zu erreichen.',
        'plan.hold_reason': 'Batterie von {start} bis {stop} mit {percent}% Ladeleistung gehalten, damit die aktuell vorhandenen {kwh:.1f} kWh nicht durch Eigenverbrauch verschwinden, bevor die Spitzenstunde mit €{peak:.3f}/kWh beginnt.',
        'plan.hold_worth_it': 'Die Batterie bis {stop} zu halten spart voraussichtlich €{saving:.2f}: €{cost:.2f} statt €{baseline:.2f}, wenn der Wechselrichter die Ladung selbst verbraucht.',
        'plan.load_note': 'Der Hausverbrauch ist wetterabhängig: {base:.2f} kW Basis plus {coeff:.2f} kW pro Grad unter {base_temp:.1f} °C. Bei einer gefühlten Temperatur von {feels:.1f} °C ({degrees:.1f} °C unter der Schwelle) rechnet der Planer mit {load:.2f} kW.',
        'plan.load_profile_head': 'Verbrauchsprofil',
        'plan.morning_peak_charge': 'Laden von 00:00 bis 06:00 gibt den langsamen letzten 20% Zeit zum Abschluss; die Morgenspitze (05:00–11:00) bleibt für Eigenverbrauch. Weiterladen ist in Ordnung, weil diese Stunden noch günstig sind.',
        'plan.no_cheap_hours': 'Batterie {soc:.0f}%; derzeit keine günstigen Stunden zum Laden auf das Ziel {target:.0f}%.',
        'plan.no_future_prices': 'Keine zukünftigen Preise verfügbar.',
        'bms.warning_title': 'BMS-Warnung',
        'bms.text': 'BMS-Warnung: {parts}',
        'bms.code_protection': 'BMS-Schutz (Entladelimit {limit:.0f} A)',
        'bms.code_limit': 'BMS reduziert Entladelimit ({limit:.0f} A)',
        'bms.code_imbalance': 'ZELLEN-Unbalance (Spread {spread} mV)',
        'bms.code_low': 'ZELLE niedrig ({voltage} mV)',
        'bms.code_fast_drop': 'schneller Zellspannungsabfall ({drop} mV/{minutes} min)',
        'bms.notification_title': 'BMS-Warnung Batterie',
        'bms.notification_message': (
            '{warning}.\n\nBMS-SOC {bms:.0f}% · effektiver SOC {soc:.0f}% · '
            'niedrigste Zelle {voltage} mV · Spread {spread} mV · Entladelimit '
            '{limit:.0f} A.\n\nDer Planer behandelt die Batterie als fast leer. '
            'Auf moderate Preise warten, dann durchgehend auf 100% für die '
            'BMS-Balancierung laden und Zellen prüfen, wenn die Unbalance bleibt.'
        ),
        'bms.cleared': 'BMS-Warnung aufgehoben; Zellspannung und -balance wieder im Bereich.',
        'plan.cell_balance_wait': (
            'Zellschutz: Batterie auf Standby, bis der Preis unter '
            'Tagesdurchschnitt −10% fällt (Tages-Ø €{avg:.3f}/kWh, Schwelle '
            '€{threshold:.3f}/kWh); Laden beginnt um {start} '
            '(€{price:.3f}/kWh).'
        ),
        'plan.cell_balance_charge': (
            'Zellschutz / BMS-Balance: laden auf {soc:.0f}% von {start} bis '
            '{stop} ({hours:.1f} Std., Durchschnitt €{avg:.3f}/kWh); danach '
            '4 Stunden für die Balancierung halten.'
        ),
        'plan.cell_balance_note': (
            'Zellschutz: Standby bis Preis unter Tagesdurchschnitt −10% '
            '(€{threshold:.3f}/kWh); laden von {start} bis {stop} '
            '({hours:.1f} Std., Ø €{avg:.3f}/kWh) auf 100%, danach 4 Stunden '
            'für BMS-Balancierung halten.'
        ),
        'plan.cell_balance_hold': (
            'Zellschutz: Batterie mit 1% Ladung auf 100% halten, '
            '4 Stunden für die BMS-Balancierung.'
        ),
        'plan.high_price_force_charge': (
            'Spitzenzeit-Vorbereitung: Preis {peak:.3f} EUR/kWh ist mehr als das '
            '3-Fache des veröffentlichten Durchschnitts ({avg:.3f}, Schwelle '
            '{threshold:.3f}). Batterie wird vor {date} {start} auf {target:.0f}% geladen.'
        ),
        'plan.high_price_force_charge_title': 'Hoher Preis: Batterie erzwungen laden',
        'plan.high_price_force_charge_cleared': (
            'Spitzenzeit vorbei; die Batterievorbereitung ist nicht mehr aktiv.'
        ),
        'plan.demo_cell_balance_note': (
            'DEMO-Zellschutz (als hätte die Warnung gestern begonnen): Standby '
            'bis unter Tagesdurchschnitt −10%, dann Laden auf 100% und 4 Std. '
            'Halten für BMS-Balancierung. Der Wechselrichter wird nicht geändert.'
        ),
        'plan.no_prices': 'Keine Preise verfügbar.',
        'plan.no_windows': 'Keine Fenster nötig: Die Batterie ist auf Zielwert und es gibt nichts zu entladen.',
        'plan.no_windows_selfuse': 'Keine Fenster nötig: Die Batterie deckt den Hausverbrauch im Allgemeinmodus aus eigenem Speicher.',
        'plan.no_windows_target': 'Keine Fenster nötig: Die Batterie ist bereits auf Zielwert und die Exportdifferenz wird nicht erreicht.',
        'plan.overview': 'Geplante Zeitfenster — {parts}.',
        'plan.overview_day': '{day}: {items}',
        'plan.overview_item': '{verb} {start}–{stop}',
        'plan.prices_available': 'Heute: feste Preise. Morgen: prognostizierte Preise (verfügbar).',
        'plan.prices_unavailable': 'Heute: feste Preise. Morgen: Preise noch nicht verfügbar.',
        'plan.profile_matched_item': '{day}: {target:.1f}°C → {source} ({source_temp:.1f}°C{near})',
        'plan.profile_matched_line': '{head}: {parts}.',
        'plan.profile_matched_summary': ' {head}: {parts}.',
        'plan.profile_nearest': ' nächstgelegene',
        'plan.profile_note': 'Der Planer nutzt das gemessene Viertelstunden-Verbrauchsprofil: durchschnittlich {load:.2f} kW, etwa {kwh:.1f} kWh pro Tag.',
        'plan.profile_temp_kwh': ', durchschn. Hausverbrauch {kwh:.1f} kWh/Tag',
        'plan.profile_temp_line': '{head} {temp:.1f}°C → {bin:.0f}°C (Bin): {values}',
        'plan.profile_temp_more': ' (+{count} mehr)',
        'plan.profile_temp_none': 'keine',
        'plan.profile_temp_summary': ' Verbrauchsschätzung: Temp. {temp:.1f}°C → Bin {lo:.0f}..{hi:.0f}°C; {count} Tag(e) ({shown}{more}){kwh}.',
        'plan.profile_test_tag': ' (Test)',
        'plan.protective_added': 'Schutzladen: Preisspitze >2,5× Durchschnitt der 24 niedrigsten ({avg:.3f}) am {day}; Aufladen auf ≥100% vor teuren Stunden (blaue Zeiten, prognostizierter SOC {soc:.0f}%).',
        'plan.protective_already': 'Schutzlade-Regel am {day} ausgelöst (Spitzenpreis >2,5× Durchschnitt der 24 niedrigsten {avg:.3f}); prognostizierter SOC {soc:.0f}% bereits ≥100% vor der Spitze.',
        'plan.protective_no_slots': 'Schutzlade-Regel am {day} ausgelöst (Spitzenpreis >2,5× Durchschnitt der 24 niedrigsten {avg:.3f}); keine verfügbaren Zeiten vor der Spitze zum Aufladen auf 100% (prognostizierter SOC {soc:.0f}%).',
        'plan.protective_reason': 'Schutzladen {minutes:.0f} Min. bei durchschn. €{avg:.3f}, um vor der Preisspitze (>2,5× Durchschnitt der 24 niedrigsten Tagespreise) ≥95% zu erreichen.',
        'plan.pv_note': 'Die PV-Prognose liefert noch {pv:.1f} kWh kostenlos. Das senkt den Tageszukauf, daher laden wir die Batterie nachts günstig, statt später teuer zu kaufen.',
        'plan.aggressive_note': 'Aggressiver Modus $$: harte SOC-Untergrenze {floor:.0f}%, PV zuerst, Laden/Entladen nur nach RTE, Batteriekosten €{wear:.3f}/kWh und Export-MwSt. {vat:.0f}% ab 2027.',
        'plan.aggressive_charge_reason': 'Aggressives Laden: {minutes:.0f} Min. durchschn. €{avg:.3f}/kWh mit {power:.0f} kW; etwa {kwh:.1f} kWh gespeichert.',
        'plan.aggressive_discharge_reason': 'Aggressives Entladen/Einspeisen: {minutes:.0f} Min. durchschn. €{avg:.3f}/kWh mit {power:.0f} kW; {kwh:.1f} kWh, davon ±{export:.1f} kWh Einspeisung.',
        'plan.aggressive_hold_reason': 'Aggressiver Standby: 1% laden, um mindestens {soc:.0f}% BMS-SOC zu halten.',
        'plan.aggressive_fallback': 'Aggressiver Modus $$ ist nicht günstiger als A; der aktuelle A-Plan bleibt aktiv.',
        'plan.self_consumption_mode': '24-Stunden-Eigenverbrauchsmodus',
        'plan.skipped_charge': 'Nachtladen übersprungen: Die günstigsten Stunden (Durchschnitt €{charge:.3f}/kWh) sind unter Berücksichtigung der Lade-/Entladeverluste (RTE {rte:.0f}%) nicht günstiger als die teuerste Stunde (Durchschnitt €{reference:.3f}/kWh).',
        'plan.standby_charge_note': 'Standby 1% laden: Mindest-SOC {soc:.0f}% erreicht; die Batterie wird auf der Mindestreserve gehalten und das Netz liefert den Hausverbrauch.',
        'plan.standby_note': 'Das Haus verbraucht etwa {standby:.1f} kW Standby; die Batterie deckt das im ECO-Modus selbst.',
        'plan.standby_reason': 'Standby: 1% laden zur Einhaltung des Mindest-SOC {soc:.0f}%; Netz liefert Hausverbrauch, Batterie entlädt nicht weiter.',
        'plan.pause_reason': 'Pause: 1% laden, um die Batterie für die Spitzenzeit zu halten; das Netz liefert den Hausverbrauch.',
        'plan.peak_charge_reason': 'Spitzenzeit-Vorbereitung: Batterie auf 100% laden zu den günstigsten verfügbaren Zeitpunkten vor der Spitze, damit während der Spitzenzeiten kein Netzstrom nötig ist.',
        'plan.summary_empty': 'Keine Fenster erforderlich.',
        'plan.tomorrow_predicted_prices': 'Morgen: prognostizierte Preise.',
        'plan.tomorrow_staged_plan': 'Vorläufiger Plan für morgen',
        'plan.trust_chosen': 'Zuverlässigste Prognose: {source}.',
        'plan.trust_chosen_accuracy': 'Zuverlässigste Prognose: {source} ({accuracy}% Genauigkeit).',
        'plan.trust_none': 'Noch keine Genauigkeitshistorie; die konfigurierte PV-Quelle wird verwendet.',
        'sensor.battery_discharge_note': 'Monat/Jahr aus Recorder-Statistiken des täglichen GoodWe-Entladezählers berechnet.',
        'setting.battery_capacity_kwh': 'Kapazität pro Batterie',
        'setting.battery_charge_kw': 'Max. Ladeleistung pro Batterie',
        'setting.battery_chemistry.lfp': 'LFP (Lithium-Eisenphosphat)',
        'setting.battery_chemistry.lto': 'LTO (Lithium-Titanat)',
        'setting.battery_chemistry.nca': 'NCA (Nickel-Kobalt-Aluminium)',
        'setting.battery_chemistry.nmc': 'NMC (Nickel-Mangan-Kobalt)',
        'setting.battery_cost': 'Batteriekosten',
        'setting.battery_count': 'Anzahl Batterien',
        'setting.battery_coupled.separate': 'Getrennte Anschlüsse / Phasen',
        'setting.battery_coupled.shared': 'Gekoppelt an einem Anschluss',
        'setting.battery_discharge_kw': 'Max. Entladeleistung pro Batterie',
        'setting.battery_phases': 'Anzahl Phasen',
        'setting.calibration_cap_percent': 'Nutzbare Wechselrichter-Lade-/Entladeleistung (%)',
        'setting.energy_tax_next_year_per_kwh': 'Energiesteuer neu',
        'setting.energy_tax_this_year_per_kwh': 'Energiesteuer aktuell',
        'setting.export_fee_next_year_per_kwh': 'Export-Aufschlag (neu)',
        'setting.export_fee_per_kwh': 'Export-Aufschlag',
        'setting.export_hours': 'Max. Einspeisedauer bei Volllast (Stunden/Tag)',
        'setting.export_min_spread': 'Minimaler Export-Spread',
        'setting.fixed_price_kwh': 'Farbschwelle im Preischart',
        'setting.grid_limit_kw': 'Netzanschlussgrenze (kW)',
        'setting.import_fee_next_year_per_kwh': 'Import-Aufschlag (neu)',
        'setting.import_fee_per_kwh': 'Import-Aufschlag',
        'setting.inverter_charge_kw': 'Max. Ladeleistung Wechselrichter',
        'setting.inverter_count': 'Anzahl Wechselrichter',
        'setting.inverter_discharge_kw': 'Max. Entladeleistung Wechselrichter',
        'setting.inverter_rated_kw': 'Wechselrichter-Nennleistung (kW, 100%)',
        'setting.kw_per_percent': 'kW pro 1% Fensterleistung',
        'setting.network_monthly_eur': 'Netzentgelte pro Monat',
        'setting.network_monthly_next_year_eur': 'Netzentgelte pro Monat (neu)',
        'setting.post_saldering_export_adjustment_per_kwh': 'Exportkorrektur nach Saldierung',
        'setting.price_source.enerprice': 'EnerPrice',
        'setting.price_source.entsoe': 'ENTSO-e / Preis-Entität',
        'setting.price_source.jeroen': 'Jeroen.nl API',
        'setting.price_source.tibber': 'Tibber',
        'setting.profile_days': 'Profiltage Verlauf (0 = unbegrenzt)',
        'setting.rte': 'Batterie-Round-Trip-Wirkungsgrad (RTE)',
        'setting.sell_fee_next_year_per_kwh': 'Vergütungsabzug (neu)',
        'setting.sell_fee_per_kwh': 'Vergütungsabzug',
        'setting.supplier_monthly_eur': 'Lieferantenkosten pro Monat',
        'setting.supplier_monthly_next_year_eur': 'Lieferantenkosten pro Monat (neu)',
        'setting.systembeheer_per_day_eur': 'Systembetriebskosten pro Tag',
        'setting.vaste_levering_per_month_eur': 'Feste Lieferkosten pro Monat',
        'setting.vat_percent': 'MwSt. auf Energiesteuer (%)',
        'setting.vermindering_eb_per_day_eur': 'Energiesteuerermäßigung pro Tag',
        'unit.days': 'Tage',
        'unit.eur_per_day': '€/Tag',
        'unit.eur_per_month': '€/Monat',
    },
}


CATALOG['nl'].update({
    'plan.detail_charge': 'Laden {start}-{stop} {pct}%: verwachte meterimport {kwh:.2f} kWh, gemiddelde kosten €{cost:.2f}.',
    'plan.detail_costs_until_now': 'Kosten tot nu: P1-import {import_now:.2f} kWh (live meterstand).',
    'plan.detail_discharge': 'Ontladen {start}-{stop} {pct}%: verwachte export {kwh:.2f} kWh, opbrengst €{rev:.2f}.',
    'plan.detail_future_costs': 'Toekomstige kosten (per 15 min): {values}',
    'plan.detail_future_revenue': 'Toekomstige opbrengst (per 15 min): {values}',
    'plan.detail_no_price_slots': 'geen prijsmomenten',
    'plan.detail_summary': 'Samenvatting: laadkosten €{charge:.2f} − ontlaadopbrengst €{discharge:.2f} = €{net:.2f}.',
    'plan.detail_unavailable': 'Plandetails niet beschikbaar: {error}',
    'prereq.battery_power': 'Batterijvermogenssensor',
    'prereq.detail_soc': 'SOC-entiteit: {entity}',
    'prereq.error': 'Fout bij controle van vereisten',
    'prereq.goodwe_name': 'GoodWe-omvormerintegratie (HACS: mletenay/goodwe)',
    'prereq.ha_builtin': 'HA ingebouwd',
    'prereq.optional': 'optioneel',
    'prereq.p1_meter': 'P1-meter / netvermogen-entiteit',
    'prereq.price_entity': 'Prijsentiteit (ENTSO-e/Nordpool-stijl)',
    'prereq.pv_entity': 'PV/zonne-energie-entiteit',
    'prereq.recorder': 'Recorder (HA ingebouwd)',
    'prereq.recorder_detail': 'nodig voor geschiedenis/statistieken',
    'prereq.solcast': 'Zonne-energievoorspelling (Solcast/Forecast.Solar)',
    'prereq.tested_goodwe': 'getest met GoodWe-integratie',
    'prereq.tested_p1': 'getest met DSMR/P1-meter',
    'prereq.tested_price_entity': 'getest met ENTSO-e/Nordpool-prijsentiteiten',
    'prereq.tested_tibber': 'getest met Tibber-integratie',
    'prereq.tibber': 'Tibber-integratie (get_prices-service)',
    'prereq.weather': 'Weerentiteit',
})

CATALOG['en'].update({
    'plan.detail_charge': 'Charge {start}-{stop} {pct}%: expected meter import {kwh:.2f} kWh, average cost €{cost:.2f}.',
    'plan.detail_costs_until_now': 'Costs until now: P1 import {import_now:.2f} kWh (live meter total).',
    'plan.detail_discharge': 'Discharge {start}-{stop} {pct}%: expected export {kwh:.2f} kWh, revenue €{rev:.2f}.',
    'plan.detail_future_costs': 'Future costs (per 15m): {values}',
    'plan.detail_future_revenue': 'Future revenue (per 15m): {values}',
    'plan.detail_no_price_slots': 'no price slots',
    'plan.detail_summary': 'Summary: charge cost €{charge:.2f} − discharge revenue €{discharge:.2f} = €{net:.2f}.',
    'plan.detail_unavailable': 'Plan detail unavailable: {error}',
    'prereq.battery_power': 'Battery power sensor',
    'prereq.detail_soc': 'SOC entity: {entity}',
    'prereq.error': 'Prerequisite check error',
    'prereq.goodwe_name': 'GoodWe inverter integration (HACS: mletenay/goodwe)',
    'prereq.ha_builtin': 'HA built-in',
    'prereq.optional': 'optional',
    'prereq.p1_meter': 'P1 meter / grid power entity',
    'prereq.price_entity': 'Price entity (ENTSO-e/Nordpool style)',
    'prereq.pv_entity': 'PV/solar entity',
    'prereq.recorder': 'Recorder (HA built-in)',
    'prereq.recorder_detail': 'required for history/statistics',
    'prereq.solcast': 'Solar forecast entity (Solcast/Forecast.Solar)',
    'prereq.tested_goodwe': 'tested with GoodWe integration',
    'prereq.tested_p1': 'tested with DSMR/P1 meter',
    'prereq.tested_price_entity': 'tested with ENTSO-e/Nordpool price entities',
    'prereq.tested_tibber': 'tested with Tibber integration',
    'prereq.tibber': 'Tibber integration (get_prices service)',
    'prereq.weather': 'Weather entity',
})

CATALOG['de'].update({
    'plan.detail_charge': 'Laden {start}-{stop} {pct}%: erwarteter Zählerimport {kwh:.2f} kWh, durchschnittliche Kosten €{cost:.2f}.',
    'plan.detail_costs_until_now': 'Kosten bis jetzt: P1-Import {import_now:.2f} kWh (Live-Zählerstand).',
    'plan.detail_discharge': 'Entladen {start}-{stop} {pct}%: erwartete Einspeisung {kwh:.2f} kWh, Erlös €{rev:.2f}.',
    'plan.detail_future_costs': 'Zukünftige Kosten (pro 15 Min.): {values}',
    'plan.detail_future_revenue': 'Zukünftige Erlöse (pro 15 Min.): {values}',
    'plan.detail_no_price_slots': 'keine Preiszeiten',
    'plan.detail_summary': 'Zusammenfassung: Ladekosten €{charge:.2f} − Entladeerlös €{discharge:.2f} = €{net:.2f}.',
    'plan.detail_unavailable': 'Plandetails nicht verfügbar: {error}',
    'prereq.battery_power': 'Batterieleistungssensor',
    'prereq.detail_soc': 'SOC-Entität: {entity}',
    'prereq.error': 'Fehler bei der Voraussetzungsprüfung',
    'prereq.goodwe_name': 'GoodWe-Wechselrichter-Integration (HACS: mletenay/goodwe)',
    'prereq.ha_builtin': 'HA integriert',
    'prereq.optional': 'optional',
    'prereq.p1_meter': 'P1-Zähler / Netzleistungs-Entität',
    'prereq.price_entity': 'Preis-Entität (ENTSO-e/Nordpool-Stil)',
    'prereq.pv_entity': 'PV-/Solar-Entität',
    'prereq.recorder': 'Recorder (HA integriert)',
    'prereq.recorder_detail': 'erforderlich für Verlauf/Statistiken',
    'prereq.solcast': 'Solarprognose-Entität (Solcast/Forecast.Solar)',
    'prereq.tested_goodwe': 'mit GoodWe-Integration getestet',
    'prereq.tested_p1': 'mit DSMR/P1-Zähler getestet',
    'prereq.tested_price_entity': 'mit ENTSO-e/Nordpool-Preis-Entitäten getestet',
    'prereq.tested_tibber': 'mit Tibber-Integration getestet',
    'prereq.tibber': 'Tibber-Integration (get_prices-Dienst)',
    'prereq.weather': 'Wetter-Entität',
})



def resolve_language(value: object) -> str:
    """Normalise a language code to one the catalog knows.

    Any Dutch, English or German variant (``nl``, ``nl-NL``, ``en-GB``,
    ``de-DE``, ...) maps onto the languages we ship; anything else falls back
    to the default.
    """
    code = str(value or "").strip().lower()
    if code.startswith("en"):
        return "en"
    if code.startswith("de"):
        return "de"
    if code.startswith("nl"):
        return "nl"
    return DEFAULT_LANGUAGE


def translate(lang: str, key: str, **params: Any) -> str:
    """Look up ``key`` for ``lang`` and fill in ``params``.

    Falls back to the default language and, failing that, to the key itself, so
    a missing translation never breaks the integration.
    """
    code = resolve_language(lang)
    catalog = CATALOG.get(code, CATALOG[DEFAULT_LANGUAGE])
    template = catalog.get(key)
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
