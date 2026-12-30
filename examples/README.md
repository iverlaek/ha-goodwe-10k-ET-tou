# GoodWe TOU dashboard card examples

Deze map bevat voorbeelden van de GoodWe TOU dashboardkaarten in het **Nederlands**, **Engels** en **Duits**.

## Visuele voorbeelden

Open de HTML-bestanden lokaal in een browser:

- [Nederlands](dashboard-cards-nl.html)
- [English](dashboard-cards-en.html)
- [Deutsch](dashboard-cards-de.html)

De voorbeelden tonen de kaarttitels, legenda's en belangrijkste labels zoals ze in de integratie zijn vertaald.

## Kopieerbare dashboardconfiguratie

Per taal staat er een YAML-bestand met alle kaarten en hun vertaalde titels:

- [dashboard-cards-nl.yaml](dashboard-cards-nl.yaml)
- [dashboard-cards-en.yaml](dashboard-cards-en.yaml)
- [dashboard-cards-de.yaml](dashboard-cards-de.yaml)

## Taal instellen

De kaarten volgen standaard de taal van Home Assistant. Met `language:` forceer je de taal per kaart:

```yaml
type: custom:goodwe-tou-planner-card
title: Laadplanning
language: nl
```

Zonder `title:` gebruikt de kaart de vertaalde standaardtitel. Met `title:` overschrijf je die titel met je eigen tekst.

## Kaarttitels per taal

| Kaart | Nederlands | English | Deutsch |
|---|---|---|---|
| Planner | Laadplanning met day-ahead stroomprijzen | Charge planning using day-ahead electricity prices | Ladeplanung mit Day-Ahead-Strompreisen |
| Energy-cost | Energiekosten | Energy costs | Energiekosten |
| Savings | Dynamische energiekosten | Dynamic energy costs | Dynamische Energiekosten |
| Cost | Elektriciteitskosten | Electricity costs | Stromkosten |
| Overview | GoodWe Time-of-Use-optimalisatie | GoodWe Time-of-Use optimisation | GoodWe Time-of-Use-Optimierung |
| Power | GoodWe vermogen | GoodWe power | GoodWe Leistung |
| Profile | Verbruiksprofiel | Consumption profile | Verbrauchsprofil |
| Log | Logboek | Log | Protokoll |
| Deviation | Afwijking | Deviation | Abweichung |
| Mode | Bedrijfsmodus | Operating mode | Betriebsmodus |
| SOC | Batterij-SOC | Battery SOC | Batterie-SoC |

## Taalcontrole

Bij de controle van de schermen en titels zijn deze punten aangepast:

- De vaste toevoeging `(day ahead)` in de overview- en plannertitel is verwijderd; titels komen nu rechtstreeks uit de taalbestanden.
- De Engelse kaarttitels zijn gelijkgetrokken (`Electricity costs`, `Energy costs`).
- De energy-costkaart ondersteunt nu `language:` en `title:`; de prijsbron/datum staat als subtitel onder de titel in plaats van de titel te overschrijven.
- De savingskaart respecteert nu de `language:`-override en gebruikt Duitse getalopmaak (`de-DE`).
- De SOC-kaart heeft nu een vertaalde standaardtitel en ondersteunt `language:`.
- De Duitse titel van de overviewkaart valt niet meer terug op Engels.
- De dashboardtitels in de integratie zijn opgeschoond en consistent gemaakt voor NL/EN/DE.
