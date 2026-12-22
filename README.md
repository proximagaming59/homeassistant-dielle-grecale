# Dielle Grecale 70 — intégration Home Assistant locale

Intégration personnalisée Home Assistant pour un poêle à granulés **Dielle Grecale 70** (module Tiemme / 4Heat), en local, sans cloud.

Version publiée : **0.9.8**.

## Fonctionnalités

- Thermostat (climate) : température ambiante, consigne, modes de fonctionnement
- Allumage et extinction du poêle
- Puissance et ventilation
- Capteurs d'état du poêle
- Estimation de la consommation de granulés et compteur de sacs

## Installation manuelle

1. Copiez le dossier `custom_components/dielle_grecale` dans le dossier `custom_components` de votre Home Assistant.
2. Redémarrez Home Assistant.
3. Ajoutez l'intégration depuis **Paramètres → Appareils et services → Ajouter une intégration → Dielle Grecale 70 - Local**.
4. Renseignez l'adresse IP locale du module Wi-Fi du poêle.

## Avertissement

Projet personnel, fourni tel quel, sans garantie. Testé sur un Dielle Grecale 70 non hydro. Utilisez-le à vos risques, et gardez toujours la possibilité de piloter le poêle manuellement.

## Crédits

Basé sur les travaux de la communauté 4Heat / Dielle pour Home Assistant.
