from rest_framework import serializers
from .models import Word, UserWordInfo, QuizResult, Meaning, UserMeaningProgress

class MeaningSerializer(serializers.ModelSerializer):
    class Meta:
        model = Meaning
        fields = ['id', 'meaning_french', 'word_type', 'components']

class WordSerializer(serializers.ModelSerializer):
    meanings = MeaningSerializer(many=True, source='meanings_rel', read_only=True)
    
    class Meta:
        model = Word
        fields = ['id', 'thai', 'meanings', 'romanization']

class UserMeaningProgressSerializer(serializers.ModelSerializer):
    meaning = MeaningSerializer(read_only=True)
    word_thai = serializers.CharField(source='user_word.word.thai', read_only=True)
    word_romanization = serializers.CharField(source='user_word.word.romanization', read_only=True)
    user_word_id = serializers.IntegerField(source='user_word.id', read_only=True)
    flashcard_infos = serializers.JSONField(source='user_word.flashcard_infos', read_only=True)
    
    class Meta:
        model = UserMeaningProgress
        fields = ['id', 'user_word_id', 'word_thai', 'word_romanization', 'meaning', 'srs_level', 'next_review_date', 'last_review_date', 'flashcard_infos']

class UserWordInfoSerializer(serializers.ModelSerializer):
    word = WordSerializer(read_only=True)
    flashcard_infos = serializers.SerializerMethodField()
    active_meaning_index = serializers.SerializerMethodField()
    meaning_progress = UserMeaningProgressSerializer(many=True, read_only=True)
    
    class Meta:
        model = UserWordInfo
        fields = [
            'id', 'word', 'x', 'y', 'z', 'cluster_id', 'cluster_label', 
            'active_meaning', 'active_meaning_index', 'flashcard_infos', 
            'is_favorite', 'srs_level', 'tags', 'add_date', 'last_review_date',
            'next_review_date', 'meaning_progress'
        ]

    def get_active_meaning_index(self, obj):
        """
        Dynamically merges Master data (Word/Meaning) with User overrides and personal sentences.
        Returns the structure expected by the frontend (flashcard.js).
        """
        master_meanings = list(Meaning.objects.filter(word=obj.word).order_by('id'))
        
        # Determine effective active index
        try:
            active_m_id = obj.active_meaning.id if obj.active_meaning else None
        except:
            active_m_id = None
            
        for i, m in enumerate(master_meanings):
            if (active_m_id == m.id) or (active_m_id is None and i == obj.active_meaning_index):
                return i
        return 0

    def get_flashcard_infos(self, obj):
        """
        Dynamically merges Master data (Word/Meaning) with User overrides and personal sentences.
        Returns the structure expected by the frontend (flashcard.js).
        """
        master_meanings = list(Meaning.objects.filter(word=obj.word).order_by('id'))
        overrides = obj.flashcard_infos or {}
        
        # Determine effective active index
        try:
            active_m_id = obj.active_meaning.id if obj.active_meaning else None
        except:
            active_m_id = None
            
        meanings_output = []
        for i, m in enumerate(master_meanings):
            is_active = (active_m_id == m.id) or (active_m_id is None and i == obj.active_meaning_index)
            
            m_data = {
                "id": m.id,
                "meaning_french": m.meaning_french,
                "word_type": m.word_type,
                "components": m.components,
                "example_french": "",
                "example_thai": "",
                "tokenized_thai": [],
                "romanized_thai": []
            }
            
            if is_active:
                # Merge overrides/personal data if this is the active meaning
                if 'custom_meaning_french' in overrides:
                    m_data["meaning_french"] = overrides['custom_meaning_french']
                if 'custom_word_type' in overrides:
                    m_data["word_type"] = overrides['custom_word_type']
                if 'custom_components' in overrides:
                    m_data["components"] = overrides['custom_components']
                
                # These are always personal and only stored in UserWordInfo
                m_data["example_french"] = overrides.get('example_french', "")
                m_data["example_thai"] = overrides.get('example_thai', "")
                m_data["tokenized_thai"] = overrides.get('tokenized_thai', [])
                m_data["romanized_thai"] = overrides.get('romanized_thai', [])
            
            meanings_output.append(m_data)

        # Handle case where master_meanings is empty (shouldn't happen with migration)
        if not meanings_output:
            meanings_output = [overrides] if overrides else []

        return {
            "romanization": overrides.get('custom_romanization', obj.word.romanization),
            "meanings": meanings_output
        }

class QuizResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizResult
        fields = '__all__'
