import json
import os
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.conf import settings
from vocab_app.models import Word, UserWordInfo
from vocab_app.views import _recompute_coordinates

class Command(BaseCommand):
    help = 'Load initial data from JSONL files'

    def handle(self, *args, **kwargs):
        base_dir = settings.BASE_DIR
        global_path = os.path.join(base_dir, 'thai_global_dataset.jsonl')
        guest_path = os.path.join(base_dir, 'guest_data_rich.jsonl')

        self.stdout.write("Clearing existing Word and UserWordInfo database...")
        UserWordInfo.objects.all().delete()
        Word.objects.all().delete()
        
        # Create guest user
        guest_user, created = User.objects.get_or_create(username="guest", defaults={'password': 'guestpassword'})
        if created:
             self.stdout.write(self.style.SUCCESS("Created guest user."))

        self.stdout.write("Loading global dataset...")
        words_to_create = []
        batch_size = 1000
        with open(global_path, 'r', encoding='utf-8') as f:
            for line in f:
                data = json.loads(line)
                thai = data.get('thai')
                meanings = data.get('infos', [])
                
                # Standardize Meanings
                for m in meanings:
                    if 'meanings_french' in m:
                        m['meaning_french'] = m.pop('meanings_french')
                    if 'meaning' in m and 'meaning_french' not in m:
                        m['meaning_french'] = m.pop('meaning')
                    
                    m.setdefault('word_type', 'Autres')
                    m.setdefault('components', [])
                    m.setdefault('example_french', '')
                    m.setdefault('example_thai', '')
                    m.setdefault('tokenized_thai', [])
                    m.setdefault('romanized_thai', [])

                w = Word(
                    thai=thai,
                    romanization=data.get('romanization', ''),
                    vector=data.get('vector', []),
                    meanings=meanings
                )
                words_to_create.append(w)
                if len(words_to_create) >= batch_size:
                    Word.objects.bulk_create(words_to_create, ignore_conflicts=True)
                    words_to_create = []

        if words_to_create:
            Word.objects.bulk_create(words_to_create, ignore_conflicts=True)
        self.stdout.write(self.style.SUCCESS("Loaded global dataset."))

        self.stdout.write("Loading guest dataset...")
        with open(guest_path, 'r', encoding='utf-8') as f:
            for line in f:
                data = json.loads(line)
                thai = data.get('thai')
                meanings = data.get('infos', [])

                # Standardize Guest Meanings
                for m in meanings:
                    if 'meanings_french' in m: m['meaning_french'] = m.pop('meanings_french')
                    if 'meaning' in m and 'meaning_french' not in m: m['meaning_french'] = m.pop('meaning')
                    m.setdefault('word_type', 'Autres')
                    m.setdefault('components', [])
                    m.setdefault('example_french', m.get('example_french', ''))
                    m.setdefault('example_thai', m.get('example_thai', ''))

                word = Word.objects.filter(thai=thai).first()
                if not word:
                    word = Word.objects.create(
                        thai=thai,
                        romanization=data.get('romanization', ''),
                        vector=data.get('vector', []),
                        meanings=meanings
                    )

                flashcard_infos = {
                    "romanization": data.get('romanization', word.romanization),
                    "meanings": meanings
                }
                
                UserWordInfo.objects.get_or_create(
                    user=guest_user,
                    word=word,
                    defaults={
                        'flashcard_infos': flashcard_infos,
                        'active_meaning_index': 0
                    }
                )
        self.stdout.write(self.style.SUCCESS("Guest dataset loaded."))
        
        self.stdout.write("Calculating initial map coordinates for guest...")
        try:
            from vocab_app import services
            services._recompute_coordinates(guest_user)
            self.stdout.write(self.style.SUCCESS("Map coordinates updated."))
        except Exception as e:
            self.stdout.write(self.style.WARNING(f"Coordinate computation failed: {e}"))
        
        self.stdout.write(self.style.SUCCESS("Database Initialization completed!"))
