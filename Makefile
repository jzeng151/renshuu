test:
	bun run test

fetch-data:
	bash scripts/fetch_data.sh

ingest:
	bun run ingest

dev:
	bun run dev

provision-speech:
	bash scripts/provision_speech.sh

speech-up:
	docker compose up -d voicevox

grader-eval:
	bun run grader-eval

e2e:
	bun run e2e

build:
	bun run build

doctor:
	bun run doctor
