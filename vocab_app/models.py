from django.db import models
from django.contrib.auth.models import User
import json

class Word(models.Model):
    thai = models.CharField(max_length=255, unique=True)
    romanization = models.CharField(max_length=255, blank=True, null=True)
    vector = models.JSONField(default=list)

    def __str__(self):
        return self.thai

class Meaning(models.Model):
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name='meanings_rel')
    meaning_french = models.CharField(max_length=255)
    word_type = models.CharField(max_length=100, blank=True, null=True)
    components = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"{self.word.thai} - {self.meaning_french}"

class UserWordInfo(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    word = models.ForeignKey(Word, on_delete=models.CASCADE)

    # Coordinates
    x = models.FloatField(default=0.0)
    y = models.FloatField(default=0.0)
    z = models.FloatField(default=0.0)

    # Personal Clustering
    cluster_id = models.IntegerField(null=True, blank=True)
    cluster_label = models.CharField(max_length=255, null=True, blank=True)

    add_date = models.DateTimeField(auto_now_add=True)

    # Flashcard specific data
    active_meaning = models.ForeignKey(Meaning, on_delete=models.SET_NULL, null=True, blank=True)
    flashcard_infos = models.JSONField(default=dict)

    is_favorite = models.BooleanField(default=False)
    tags = models.JSONField(default=list)

    @property
    def srs_level(self):
        """Returns the lowest SRS level of all active meanings for this word."""
        levels = self.meaning_progress.values_list('srs_level', flat=True)
        return min(levels) if levels else 0

    @property
    def next_review_date(self):
        """Returns the earliest next review date among all active meanings."""
        dates = self.meaning_progress.filter(next_review_date__isnull=False).values_list('next_review_date', flat=True)
        return min(dates) if dates else None

    @property
    def last_review_date(self):
        """Returns the most recent last review date."""
        dates = self.meaning_progress.filter(last_review_date__isnull=False).values_list('last_review_date', flat=True)
        return max(dates) if dates else None

    class Meta:
        unique_together = ('user', 'word')

class UserMeaningProgress(models.Model):
    """Tracks SRS progress for a specific meaning of a word."""
    user_word = models.ForeignKey(UserWordInfo, on_delete=models.CASCADE, related_name='meaning_progress')
    meaning = models.ForeignKey(Meaning, on_delete=models.CASCADE)
    
    srs_level = models.IntegerField(default=0)
    next_review_date = models.DateTimeField(null=True, blank=True)
    last_review_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('user_word', 'meaning')

    def __str__(self):
        return f"{self.user_word.user.username} - {self.meaning.meaning_french} (Lv {self.srs_level})"

class QuizResult(models.Model):
    QUIZ_TYPES = [
        ('fr2th', 'French to Thai'),
        ('th2fr', 'Thai to French'),
        ('audio', 'Audio'),
        ('sentence', 'Sentence Completion'),
    ]

    RESULT_TYPES = [
        ('fail', 'False'),
        ('hard', 'Hard'),
        ('good', 'Good'),
        ('easy', 'Easy'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    word = models.ForeignKey(Word, on_delete=models.CASCADE)
    quiz_id = models.CharField(max_length=100)
    quiz_type = models.CharField(max_length=20, choices=QUIZ_TYPES)
    result = models.CharField(max_length=20, choices=RESULT_TYPES)
    review_date = models.DateTimeField(auto_now_add=True)

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    preferred_clusters = models.IntegerField(default=7)

    def __str__(self):
        return f"{self.user.username}'s Profile"
