"""
Populate Word table from thai_global_dataset.jsonl.
Loads ~8300 words with vectors and meanings into the DB.

Usage:
    python manage.py populate_db
"""
import json
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from vocab_app.models import Word


class Command(BaseCommand):
    help = 'Populate the Word table from thai_global_dataset.jsonl'

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            type=str,
            default='thai_global_dataset.jsonl',
            help='Path to JSONL file (relative to BASE_DIR or absolute)'
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear all existing Word records before importing'
        )

    def handle(self, *args, **options):
        jsonl_file = options['file']

        # Resolve path
        if not os.path.isabs(jsonl_file):
            jsonl_file = os.path.join(settings.BASE_DIR, jsonl_file)

        if not os.path.exists(jsonl_file):
            self.stderr.write(self.style.ERROR(f"File not found: {jsonl_file}"))
            return

        if options['clear']:
            count = Word.objects.count()
            Word.objects.all().delete()
            self.stdout.write(self.style.WARNING(f"Cleared {count} existing Word records."))

        self.stdout.write(f"Loading words from {jsonl_file}...")

        words_to_create = []
        words_to_update = []
        existing_thai = set(Word.objects.values_list('thai', flat=True))
        batch_size = 500
        total_loaded = 0
        skipped = 0

        with open(jsonl_file, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue

                try:
                    entry = json.loads(line)
                except json.JSONDecodeError as e:
                    self.stderr.write(f"  Line {line_num}: JSON parse error: {e}")
                    continue

                thai = entry.get('thai', '').strip()
                if not thai:
                    skipped += 1
                    continue

                vector = entry.get('vector', [])
                romanization = entry.get('romanization', '')
                raw_infos = entry.get('infos', [])

                # Normalize meanings to consistent format
                meanings = []
                for info in raw_infos:
                    meaning = {
                        "meaning_french": info.get('meaning_french', info.get('meanings_french', '')),
                        "word_type": info.get('word_type', 'Autres'),
                        "components": info.get('components', []),
                        "example_french": info.get('example_french', ''),
                        "example_thai": info.get('example_thai', ''),
                        "tokenized_thai": info.get('tokenized_thai', []),
                        "romanized_thai": info.get('romanized_thai', []),
                    }
                    meanings.append(meaning)

                if thai in existing_thai:
                    # Update existing word
                    skipped += 1
                    continue

                words_to_create.append(Word(
                    thai=thai,
                    meanings=meanings,
                    romanization=romanization,
                    vector=vector if len(vector) == 768 else [],
                ))
                existing_thai.add(thai)
                total_loaded += 1

                # Batch create
                if len(words_to_create) >= batch_size:
                    Word.objects.bulk_create(words_to_create, ignore_conflicts=True)
                    self.stdout.write(f"  Created {total_loaded} words so far...")
                    words_to_create = []

        # Final batch
        if words_to_create:
            Word.objects.bulk_create(words_to_create, ignore_conflicts=True)

        final_count = Word.objects.count()
        self.stdout.write(self.style.SUCCESS(
            f"Done! Loaded {total_loaded} new words. "
            f"Skipped {skipped}. "
            f"Total words in DB: {final_count}"
        ))
