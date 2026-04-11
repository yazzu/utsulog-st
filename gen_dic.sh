#!/bin/bash
docker compose run --rm --no-deps utsulog-st python batch_wordlist/extract_gametitle.py
docker compose run --rm --no-deps utsulog-st python batch_wordlist/search_game_words.py
docker compose run --rm --no-deps utsulog-st python batch_wordlist/extract_payed_listener.py
docker compose run --rm --no-deps utsulog-st python batch_wordlist/merge_wordlist.py
