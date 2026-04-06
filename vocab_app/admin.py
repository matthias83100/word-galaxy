from django.contrib import admin
from .models import Word, UserWordInfo, QuizResult, Meaning, UserMeaningProgress

@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    list_display = ('thai', 'romanization')
    search_fields = ('thai', 'romanization')

@admin.register(UserWordInfo)
class UserWordInfoAdmin(admin.ModelAdmin):
    list_display = ('user', 'word_thai', 'word_romanization', 'srs_level', 'next_review_date', 'last_review_date', 'add_date', 'is_favorite')
    list_filter = ('user', 'is_favorite', 'cluster_label', 'add_date')
    search_fields = ('word__thai', 'word__romanization', 'user__username', 'cluster_label')
    date_hierarchy = 'add_date'
    ordering = ('-add_date',)

    def word_thai(self, obj):
        return obj.word.thai
    word_thai.short_description = 'Thai'
    word_thai.admin_order_field = 'word__thai'

    def word_romanization(self, obj):
        return obj.word.romanization
    word_romanization.short_description = 'Romanization'
    word_romanization.admin_order_field = 'word__romanization'

@admin.register(QuizResult)
class QuizResultAdmin(admin.ModelAdmin):
    list_display = ('user', 'word_thai', 'quiz_type', 'result', 'review_date')
    list_filter = ('user', 'quiz_type', 'result', 'review_date')
    search_fields = ('word__thai', 'word__romanization', 'user__username')
    date_hierarchy = 'review_date'
    
    def word_thai(self, obj):
        return obj.word.thai
    word_thai.short_description = 'Word'
    word_thai.admin_order_field = 'word__thai'

@admin.register(UserMeaningProgress)
class UserMeaningProgressAdmin(admin.ModelAdmin):
    list_display = ('user_word', 'meaning', 'srs_level', 'next_review_date', 'last_review_date')
    list_filter = ('srs_level', 'next_review_date')
    search_fields = ('user_word__word__thai', 'meaning__meaning_french')
