from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from .models import Word, UserWordInfo, QuizResult, Meaning, UserMeaningProgress
from .serializers import UserWordInfoSerializer, QuizResultSerializer, UserMeaningProgressSerializer
from . import services
import numpy as np
from datetime import timedelta
import json

# SRS interval ladder (in minutes)
SRS_INTERVALS = [1, 10, 1440, 4320, 10080, 20160, 43200, 129600, 259200]

def get_srs_interval(level):
    """Return timedelta for a given SRS level."""
    idx = min(level, len(SRS_INTERVALS) - 1)
    return timedelta(minutes=SRS_INTERVALS[idx])


def index(request):
    context = {
        'is_guest': not request.user.is_authenticated
    }
    return render(request, 'vocab_app/index.html', context)


from .forms import SignUpForm, LoginForm

def signup_view(request):
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('index')
    else:
        form = SignUpForm()
    return render(request, 'vocab_app/signup.html', {'form': form})

def login_view(request):
    if request.method == 'POST':
        form = LoginForm(data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('index')
    else:
        form = LoginForm()
    return render(request, 'vocab_app/login.html', {'form': form})

def logout_view(request):
    logout(request)
    return redirect('index')



class MapDataView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        if request.user.is_authenticated:
            user_words = UserWordInfo.objects.filter(user=request.user).select_related('word')
            serializer = UserWordInfoSerializer(user_words, many=True)
            
            preferred_clusters = 7
            try:
                from .models import UserProfile
                profile, _ = UserProfile.objects.get_or_create(user=request.user)
                preferred_clusters = profile.preferred_clusters
            except: pass
            
            return Response({
                "words": serializer.data,
                "preferred_clusters": preferred_clusters
            })
        else:
            # Serve from static JSON for guests
            import json
            import os
            from django.conf import settings
            json_path = os.path.join(settings.BASE_DIR, 'vocab_app', 'static', 'vocab_app', 'data', 'guest_galaxy.json')
            if os.path.exists(json_path):
                with open(json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return Response({
                        "words": data,
                        "preferred_clusters": 7
                    })
            return Response({"words": [], "preferred_clusters": 7})


class SearchWordView(APIView):
    """Step 1: Check DB or Scrape for a word to get its meanings."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        thai = request.query_params.get('thai')
        if not thai:
            return Response({"error": "Thai word is required."}, status=status.HTTP_400_BAD_REQUEST)
        
        # 1. Check DB Word
        word = Word.objects.filter(thai=thai).first()
        if word:
            meanings = Meaning.objects.filter(word=word).order_by('id')
            if meanings.exists():
                return Response({
                    "source": "db",
                    "thai": word.thai,
                    "romanization": word.romanization,
                    "meanings": [
                        {
                            "meaning_french": m.meaning_french,
                            "word_type": m.word_type,
                            "components": m.components,
                            "example_french": "", "example_thai": "", "tokenized_thai": [], "romanized_thai": []
                        } for m in meanings
                    ]
                }, status=status.HTTP_200_OK)
        
        # 2. Scrape/Gemini
        try:
            meanings = services.get_componants(thai)
            if meanings:
                # Scraper returns: [{'word_type': '...', 'meaning': '...', 'componants': ...}, ...]
                return Response({
                    "source": "scraper",
                    "thai": thai,
                    "meanings": meanings
                }, status=status.HTTP_200_OK)
        except Exception as e:
            print(f"Scraping error: {e}")
            
        return Response({"error": "Could not find meaning."}, status=status.HTTP_404_NOT_FOUND)


class PreviewFlashcardView(APIView):
    """Step 2: Generate sentences for selected meanings if missing."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        thai = request.data.get('thai')
        selected_meanings = request.data.get('selected_meanings', [])
        
        if not thai or not selected_meanings:
             return Response({"error": "Thai and selected_meanings are required."}, status=status.HTTP_400_BAD_REQUEST)

        global_romanization = request.data.get('romanization', '')
        
        enriched_meanings = []
        for sm in selected_meanings:
            # Handle both formats (meaning_french from guest, meaning from scraper)
            french = sm.get('meaning_french', sm.get('meaning', '')) 
            ex_fr = sm.get('example_french', '')
            ex_th = sm.get('example_thai', '')
            
            # Use 'meaning_french' uniformly moving forward
            sm['meaning_french'] = french
            
            if not ex_fr or not ex_th:
                try:
                    if ex_fr:
                        sent_data = services.get_sentence_data(thai, french, ex_fr)
                        if sent_data:
                            sm['example_thai'] = sent_data.thai_sentence
                            sm['tokenized_thai'] = sent_data.sub_words
                            sm['romanized_thai'] = sent_data.sub_words_romanization
                            if not global_romanization:
                                for w, r in zip(sent_data.sub_words, sent_data.sub_words_romanization):
                                    if w == thai: global_romanization = r; break
                    else:
                        sent_data = services.get_sentence_and_data(thai, french)
                        if sent_data:
                            sm['example_french'] = sent_data.french_sentence
                            sm['example_thai'] = sent_data.thai_sentence
                            sm['tokenized_thai'] = sent_data.sub_words
                            sm['romanized_thai'] = sent_data.sub_words_romanization
                            if not global_romanization:
                                for w, r in zip(sent_data.sub_words, sent_data.sub_words_romanization):
                                    if w == thai: global_romanization = r; break
                except Exception as e:
                    print(f"Error generating gemini sentence: {e}")
            enriched_meanings.append(sm)

        flashcard_infos = {
            "romanization": global_romanization,
            "meanings": enriched_meanings,
        }
        return Response(flashcard_infos, status=status.HTTP_200_OK)


class AddWordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        thai = request.data.get('thai')
        flashcard_infos = request.data.get('flashcard_infos')
        all_system_meanings = request.data.get('all_system_meanings', [])
        active_meaning_index = request.data.get('active_meaning_index', 0)
        
        if not thai or not flashcard_infos:
            return Response({"error": "Thai and flashcard_infos are required."}, status=status.HTTP_400_BAD_REQUEST)

        romanization = flashcard_infos.get('romanization', '')

        # 1. Get or Create Word
        word, created = Word.objects.get_or_create(thai=thai)
        # - [x] Define `Meaning` model and update `UserWordInfo` in `models.py`
        # - [x] Run Django migrations
        # - [x] Create and run data migration script (JSON to Relational)
        # - [x] Refactor `services.py` (`get_componants`, etc.)
        # - [x] Refactor `serializers.py` with merge logic (Master + Overrides)
        # - [x] Refactor `views.py` (Search, Preview, Add, Update, MapData)
        # - [x] Update `Word` model to remove/deprecate `meanings` field
        if romanization and not word.romanization:
            word.romanization = romanization
            word.save(update_fields=['romanization'])

        # 2. Master Meanings
        for m_data in all_system_meanings:
            Meaning.objects.get_or_create(
                word=word,
                meaning_french=m_data.get('meaning_french'),
                word_type=m_data.get('word_type'),
                defaults={'components': m_data.get('components', [])}
            )
        
        # 2. Check if user already has it
        if UserWordInfo.objects.filter(user=request.user, word=word).exists():
            existing = UserWordInfo.objects.get(user=request.user, word=word)
            return Response(UserWordInfoSerializer(existing).data, status=status.HTTP_200_OK)

        # 3. Active Meaning Selection
        master_meanings = list(Meaning.objects.filter(word=word).order_by('id'))
        active_m_obj = master_meanings[active_meaning_index] if 0 <= active_meaning_index < len(master_meanings) else None
        
        # 4. Extract personal data for flashcard_infos
        # Note: frontend still sends 'meanings' list in flashcard_infos
        m_list = flashcard_infos.get('meanings', [])
        actual_m = m_list[active_meaning_index] if len(m_list) > active_meaning_index else {}
        
        personal_info = {
            "example_french": actual_m.get('example_french', ""),
            "example_thai": actual_m.get('example_thai', ""),
            "tokenized_thai": actual_m.get('tokenized_thai', []),
            "romanized_thai": actual_m.get('romanized_thai', []),
        }
        # Overrides
        if flashcard_infos.get('romanization') != word.romanization:
            personal_info['custom_romanization'] = flashcard_infos.get('romanization')
        if active_m_obj:
            if actual_m.get('meaning_french') != active_m_obj.meaning_french:
                personal_info['custom_meaning_french'] = actual_m.get('meaning_french')
            if actual_m.get('word_type') != active_m_obj.word_type:
                personal_info['custom_word_type'] = actual_m.get('word_type')

        # 5. Create UserWordInfo
        user_word = UserWordInfo.objects.create(
            user=request.user,
            word=word,
            active_meaning=active_m_obj,
            flashcard_infos=personal_info
        )

        # 6. Create initial UserMeaningProgress for the active sense
        if active_m_obj:
            UserMeaningProgress.objects.get_or_create(
                user_word=user_word,
                meaning=active_m_obj
            )

        # 7. Update Coordinates & Clusters for the whole user universe
        try:
            services._recompute_coordinates(request.user)
        except Exception as e:
            print(f"Error recomputing coordinates: {e}")

        user_word.refresh_from_db()
        return Response(UserWordInfoSerializer(user_word).data, status=status.HTTP_201_CREATED)

class WordSuggestionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        cluster = request.query_params.get('cluster', 'all')
        user_words_qs = UserWordInfo.objects.filter(user=request.user)
        if cluster != 'all' and cluster != '':
            try:
                user_words_qs = user_words_qs.filter(cluster_id=int(cluster))
            except: pass
        user_thai = list(user_words_qs.values_list('word__thai', flat=True))
        suggestions = services.suggest_new_words(user_thai)
        return Response(suggestions)


class QuizWordsView(APIView):
    """Return specific meanings due for SRS review."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        count = int(request.query_params.get('count', 10))
        now = timezone.now()

        from django.db.models import Q
        due_meanings = (
            UserMeaningProgress.objects
            .filter(user_word__user=request.user)
            .filter(Q(next_review_date__lte=now) | Q(next_review_date__isnull=True))
            .select_related('user_word__word', 'meaning')
            .order_by('?')[:count]
        )

        serializer = UserMeaningProgressSerializer(due_meanings, many=True)
        return Response(serializer.data)


class QuizSubmissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        # Expecting: meaning_id, result, quiz_type, quiz_id
        # 'word' field is also kept for QuizResult history
        data = request.data.copy()
        data['user'] = request.user.id
        
        # Determine internal Word ID if only meaning_id is provided
        meaning_progress_id = data.get('meaning_id')
        try:
            progress = UserMeaningProgress.objects.get(id=meaning_progress_id, user_word__user=request.user)
            data['word'] = progress.user_word.word.id
        except UserMeaningProgress.DoesNotExist:
            return Response({"error": "Meaning progress record not found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = QuizResultSerializer(data=data)
        if serializer.is_valid():
            serializer.save()

            # --- SRS Update for specific sense ---
            result = data.get('result')
            now = timezone.now()

            if result == 'fail':
                progress.srs_level = 0
                progress.next_review_date = now
            elif result == 'hard':
                interval = get_srs_interval(progress.srs_level)
                progress.next_review_date = now + interval * 0.5
            elif result == 'good':
                progress.srs_level += 1
                interval = get_srs_interval(progress.srs_level)
                progress.next_review_date = now + interval
            elif result == 'easy':
                progress.srs_level += 2
                interval = get_srs_interval(progress.srs_level)
                progress.next_review_date = now + interval * 1.5

            progress.last_review_date = now
            progress.save()

            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DeleteWordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, uwi_id):
        try:
            uwi = UserWordInfo.objects.get(id=uwi_id, user=request.user)
        except UserWordInfo.DoesNotExist:
            return Response({"error": "Word not found."}, status=status.HTTP_404_NOT_FOUND)

        word = uwi.word
        uwi.delete()

        # Delete orphan Word if no other users reference it
        if not UserWordInfo.objects.filter(word=word).exists():
            word.delete()

        # Recompute coordinates for remaining words
        services._recompute_coordinates(request.user)

        return Response({"status": "deleted"}, status=status.HTTP_200_OK)


class UpdateWordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request, uwi_id):
        try:
            uwi = UserWordInfo.objects.get(id=uwi_id, user=request.user)
        except UserWordInfo.DoesNotExist:
            return Response({"error": "Word not found."}, status=status.HTTP_404_NOT_FOUND)

        data = request.data
        
        if 'delete_meaning_id' in data:
            del_id = data['delete_meaning_id']
            try:
                Meaning.objects.get(id=del_id, word=uwi.word).delete()
            except Meaning.DoesNotExist:
                pass

        # If user updates the flashcard entirely or changes active_meaning_index
        if 'active_meaning_index' in data:
            new_idx = data['active_meaning_index']
            master_meanings = list(Meaning.objects.filter(word=uwi.word).order_by('id'))
            if 0 <= new_idx < len(master_meanings):
                new_meaning = master_meanings[new_idx]
                uwi.active_meaning = new_meaning
                
                # Ensure UserMeaningProgress exists for the newly activated sense
                UserMeaningProgress.objects.get_or_create(
                    user_word=uwi,
                    meaning=new_meaning
                )

        if 'flashcard_infos' in data:
            # Flatten the incoming structure if it's the old format
            raw_info = data['flashcard_infos']
            if 'meanings' in raw_info and isinstance(raw_info['meanings'], list):
                # We need the effective index to extract one active meaning
                master_m_list = list(Meaning.objects.filter(word=uwi.word).order_by('id'))
                idx = 0
                if uwi.active_meaning:
                    for i, m in enumerate(master_m_list):
                        if m.id == uwi.active_meaning.id:
                            idx = i
                            break
                            
                actual_m = raw_info['meanings'][idx] if len(raw_info['meanings']) > idx else {}
                
                personal_info = {
                    "example_french": actual_m.get('example_french', ""),
                    "example_thai": actual_m.get('example_thai', ""),
                    "tokenized_thai": actual_m.get('tokenized_thai', []),
                    "romanized_thai": actual_m.get('romanized_thai', []),
                }
                # Overrides
                if raw_info.get('romanization') != uwi.word.romanization:
                    personal_info['custom_romanization'] = raw_info.get('romanization')
                if uwi.active_meaning:
                    if actual_m.get('meaning_french') != uwi.active_meaning.meaning_french:
                        personal_info['custom_meaning_french'] = actual_m.get('meaning_french')
                    if actual_m.get('word_type') and actual_m.get('word_type') != uwi.active_meaning.word_type:
                        personal_info['custom_word_type'] = actual_m.get('word_type')
                
                uwi.flashcard_infos = personal_info
            else:
                uwi.flashcard_infos = raw_info
            
        uwi.save()

        uwi.refresh_from_db()
        return Response(UserWordInfoSerializer(uwi).data, status=status.HTTP_200_OK)


class UpdateSettingsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        cluster_count = request.data.get('preferred_clusters')
        if cluster_count is None:
            return Response({"error": "preferred_clusters is required."}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            cluster_count = int(cluster_count)
            # Ensure it's between 2 and 15
            cluster_count = max(2, min(15, cluster_count))
            
            from .models import UserProfile
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            profile.preferred_clusters = cluster_count
            profile.save()
            
            # Trigger recompute
            services._recompute_coordinates(request.user, num_clusters=cluster_count)
            
            return Response({"status": "updated", "preferred_clusters": cluster_count})
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
