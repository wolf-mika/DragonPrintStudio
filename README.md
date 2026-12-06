# Dragon Print & Scan Studio (`v1.0.0`)

Application de bureau Windows (PySide6) et outil d'impression / numérisation conçu par **Plombier Michael**, sans publicité ni création de compte, avec indicateurs d'état par LED verte, aperçu adapté au ratio et masquage des chemins locaux sensibles dans l'historique.

---

## Nouveautés & fonctionnalités clés

### 1. Impression & photocopie rapide
* **Détection réseau et IP manuelle** : découverte automatique des imprimantes / scanners sur le réseau local ou saisie directe d'une adresse IP.
* **Préréglages rapides** : profils instantanés pour **Document / Facture** et **Photo HD**.
* **Formats et mises en page** : formats standards, formats personnalisés, planches multi-photos (`1x1`, `2x2`, `3x2`, `4x4`), enveloppes, cartes postales et photos d'identité (`ID_35x45`), avec modes d'ajustement `contain` et `cover`.
* **Recto-verso manuel et photocopie** : gestion des pages paires/impaires pour le recto-verso manuel et numérisation vers impression en un clic.

### 2. Numérisation eSCL
* **Acquisition réseau eSCL** : réglage de la résolution (`DPI`), du mode couleur (`Couleur`, `Niveaux de gris`, `Sépia`), du format de sortie (`JPG`, `PDF`) et du préfixe de lot.

### 3. Studio photo & outils avancés
* **Réglages de base** : luminosité, contraste, saturation, netteté et température de couleur.
* **Effets photo** : `Éclat / Vif`, `N&B dramatique`, `Vintage / Sépia chaud`, `Doux / Flou léger`, `Contours / Croquis` et **Contre-jour** (rattrapage sélectif des zones sombres via masque de luminance et amélioration locale du contraste/netteté).
* **Géométrie, cadres et filigrane** : rotation (`+90°`, `180°`, `270°` et réglage fin), miroir horizontal/vertical, bordures, recadrage en pourcentage, filigrane optionnel et **réinitialisation** en un clic.
* **Export PDF multipage & historique** : assemblage de plusieurs visuels en PDF multipage et journal local des actions sans exposition des chemins sensibles.

---

## Tutoriel d'installation et de prise en main (Windows)

1. **Installer l'application** :
   * Exécuter `Setup_DragonPrintStudio_PlombierMichael.exe` (généré dans `C:\DragonPrintStudio_Build\Output\`).
   * L'installation s'effectue par défaut dans `C:\DragonPrintStudio` avec l'icône `dragon.ico`.
2. **Connecter l'imprimante / scanner** :
   * Ouvrir **Dragon Print & Scan Studio** et vérifier le voyant d'état vert.
   * Sélectionner l'équipement détecté sur le réseau ou saisir son IP locale (ex. `192.168.0.100`).
3. **Numériser ou charger un fichier** :
   * Choisir un fichier image/PDF ou lancer un scan **eSCL** avec la résolution (`DPI`), le format et le préfixe souhaités.
4. **Retoucher dans le Studio photo** :
   * Ajuster luminosité, contraste, saturation, netteté, température ou appliquer **Contre-jour** depuis la liste **Effet photo**.
   * Utiliser **Réinitialiser photo** ou **Réinitialiser retouches** pour revenir à l'état initial à tout moment.
5. **Imprimer ou exporter en PDF multipage** :
   * Choisir la grille (`1x1`, `2x2`, `3x2`, `4x4`, `ID_35x45`), le nombre de copies ou l'export **PDF multipage**, puis lancer l'impression ou l'enregistrement.

---

## Captures d'écran

Placez vos captures d'écran dans le dossier `docs/` du dépôt (`wolf-mika/DragonPrintStudio`) puis mettez à jour les liens ci-dessous si besoin :

* **Vue principale (Impression & Scan eSCL)** : `docs/capture-main.png`
* **Studio photo & effet Contre-jour** : `docs/capture-studio-contre-jour.png`
* **Mises en page & export PDF multipage** : `docs/capture-layouts-pdf.png`

---

## Auteur

Développé par **Plombier Michael** — Dépôt : `wolf-mika/DragonPrintStudio` (`v1.0.0`).
