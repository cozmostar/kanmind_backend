from django.contrib.auth import authenticate
from rest_framework import serializers

from ..models import Board, Comment, Task, UserAccount


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = UserAccount
        fields = ['id', 'email', 'fullname']


class RegistrationSerializer(serializers.Serializer):
    fullname = serializers.CharField(max_length=255)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    repeated_password = serializers.CharField(write_only=True, min_length=8)

    def validate_email(self, value):
        email = value.strip().lower()
        if UserAccount.objects.filter(email=email).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return email

    def validate(self, attrs):
        if attrs['password'] != attrs['repeated_password']:
            raise serializers.ValidationError({'repeated_password': 'Passwords do not match.'})
        return attrs

    def create(self, validated_data):
        validated_data.pop('repeated_password')
        password = validated_data.pop('password')
        return UserAccount.objects.create_user(password=password, **validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get('request'),
            email=attrs['email'],
            password=attrs['password'],
        )
        if not user:
            raise serializers.ValidationError('Invalid credentials.')
        attrs['user'] = user
        return attrs


class BoardWriteSerializer(serializers.ModelSerializer):
    members = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=UserAccount.objects.all(),
        required=False,
    )

    class Meta:
        model = Board
        fields = ['id', 'title', 'members']

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError('Board title must be at least 3 characters.')
        return value

    def create(self, validated_data):
        members = validated_data.pop('members', [])
        request = self.context['request']
        board = Board.objects.create(owner=request.user, **validated_data)
        board.members.set(members)
        return board

    def update(self, instance, validated_data):
        members = validated_data.pop('members', None)
        instance.title = validated_data.get('title', instance.title).strip()
        instance.save(update_fields=['title', 'updated_at'])
        if members is not None:
            instance.members.set(members)
        return instance


class BoardTaskSerializer(serializers.ModelSerializer):
    assignee = UserSummarySerializer(read_only=True)
    reviewer = UserSummarySerializer(read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        source='assignee',
        queryset=UserAccount.objects.all(),
        allow_null=True,
        required=False,
        write_only=True,
    )
    reviewer_id = serializers.PrimaryKeyRelatedField(
        source='reviewer',
        queryset=UserAccount.objects.all(),
        allow_null=True,
        required=False,
        write_only=True,
    )
    comments_count = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            'id',
            'board',
            'title',
            'description',
            'status',
            'priority',
            'assignee',
            'reviewer',
            'assignee_id',
            'reviewer_id',
            'due_date',
            'comments_count',
        ]

    def get_comments_count(self, obj):
        return obj.comments.count()

    def validate(self, attrs):
        board = attrs.get('board', getattr(self.instance, 'board', None))
        user = self.context['request'].user
        if self.instance and 'board' in attrs and attrs['board'] != self.instance.board:
            raise serializers.ValidationError({'board': 'Changing the board is not allowed.'})
        if board and user not in board.members.all() and board.owner != user:
            raise serializers.ValidationError({'board': 'You are not a member of this board.'})
        return attrs

    def create(self, validated_data):
        request = self.context['request']
        created_by = validated_data.pop('created_by', request.user)
        return Task.objects.create(created_by=created_by, **validated_data)


class TaskCommentSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ['id', 'author', 'content', 'created_at']

    def get_author(self, obj):
        return obj.author.fullname

    def validate_content(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Comment content cannot be empty.')
        return value
