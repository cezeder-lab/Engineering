# Gantic en artefact claude.ai

Portage de cezeder-lab/gantic publié comme artefact « Gantic » (slug 25135014-9e34-4dee-9a1c-df121d4edfd4), données dans la base de l'artefact.

- Stockage : `src/lib/claudeDbStorage.ts`. Documents : `projects/<id>` = `{project, tasks, updatedAt}` (format d'export Gantic, lisible par `iagenda/scripts/pilotage.py`), `gantic/meta`, `gantic/templates`.
- Cadre artefact : dialogues intégrés (`src/lib/dialogs.ts`), téléchargements via la capability `downloads` (`src/lib/downloads.ts`), bandeaux de stockage (`src/components/StorageBanner.tsx`).
- Capabilities déclarées : db, user, downloads.
- Rebuild : `npm install && npm run build`, puis publier `dist/` (index.html, assets/) sur le même slug ; le lien favicon a été retiré de dist/index.html à la main.
- Tests locaux : `python3 test/run_tests.py` (Playwright, faux runtime `test/stub_runtime.js`).
