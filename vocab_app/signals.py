import json
import os
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from django.conf import settings
from .models import Word, UserWordInfo, Meaning, UserMeaningProgress, UserProfile


@receiver(post_save, sender=User)
def create_user_related_records(sender, instance, created, **kwargs):
    if created:
        # Create profile
        UserProfile.objects.get_or_create(user=instance)

        # Create guest collection
        json_path = os.path.join(settings.BASE_DIR, 'vocab_app', 'static', 'vocab_app', 'data', 'guest_galaxy.json')
        if not os.path.exists(json_path):
            return

        with open(json_path, 'r', encoding='utf-8') as f:
            guest_words = json.load(f)

        for item in guest_words:
            word_data = item['word']

            # Extract meanings from flashcard_infos.meanings (new format)
            fi = item.get('flashcard_infos', {})
            meanings = fi.get('meanings', [])
            romanization = fi.get('romanization', word_data.get('romanization', ''))

            # 1. Get or create the base word
            word, _ = Word.objects.get_or_create(
                thai=word_data['thai'],
                defaults={
                    'romanization': romanization,
                }
            )

            # 2. Ensure meanings exist in master table
            for m_data in meanings:
                Meaning.objects.get_or_create(
                    word=word,
                    meaning_french=m_data.get('meaning_french'),
                    word_type=m_data.get('word_type', ''),
                    defaults={'components': m_data.get('components', [])}
                )

            # 3. Create UserWordInfo
            master_meanings = list(Meaning.objects.filter(word=word).order_by('id'))
            active_idx = item.get('active_meaning_index', 0)
            active_m = master_meanings[active_idx] if active_idx < len(master_meanings) else (master_meanings[0] if master_meanings else None)

            # Extract personal data (sentences) to stay in UserWordInfo
            actual_m = meanings[active_idx] if len(meanings) > active_idx else {}
            personal_info = {
                "example_french": actual_m.get('example_french', ""),
                "example_thai": actual_m.get('example_thai', ""),
                "tokenized_thai": actual_m.get('tokenized_thai', []),
                "romanized_thai": actual_m.get('romanized_thai', []),
            }
            if fi.get('romanization') != word.romanization:
                personal_info['custom_romanization'] = fi.get('romanization')
            if active_m and actual_m.get('meaning_french') != active_m.meaning_french:
                personal_info['custom_meaning_french'] = actual_m.get('meaning_french')

            uwi = UserWordInfo.objects.create(
                user=instance,
                word=word,
                x=item.get('x', 0),
                y=item.get('y', 0),
                z=item.get('z', 0),
                cluster_id=item.get('cluster_id'),
                cluster_label=item.get('cluster_label', ''),
                flashcard_infos=personal_info,
                active_meaning=active_m,
                is_favorite=False,
                tags=item.get('tags', [])
            )

            # 4. Initialize progress for all meanings
            for m in master_meanings:
                UserMeaningProgress.objects.get_or_create(
                    user_word=uwi,
                    meaning=m
                )
