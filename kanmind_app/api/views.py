from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.authtoken.models import Token

from ..models import Board, Comment, Task, UserAccount
from .permissions import IsBoardMemberOrOwner, IsBoardOwner, IsCommentAuthorOrBoardOwner, IsTaskAccessible
from .serializers import (
    BoardTaskSerializer,
    BoardWriteSerializer,
    LoginSerializer,
    RegistrationSerializer,
    TaskCommentSerializer,
    UserSummarySerializer,
)


class RegistrationView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                'token': token.key,
                'fullname': user.fullname,
                'email': user.email,
                'user_id': user.id,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                'token': token.key,
                'fullname': user.fullname,
                'email': user.email,
                'user_id': user.id,
            },
            status=status.HTTP_200_OK,
        )


class EmailCheckView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        email = request.query_params.get('email', '').strip().lower()
        if not email:
            return Response({'email': ['This query parameter is required.']}, status=status.HTTP_400_BAD_REQUEST)
        user = get_object_or_404(UserAccount, email=email)
        return Response(UserSummarySerializer(user).data)


class BoardViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    lookup_field = 'pk'

    def get_queryset(self):
        user = self.request.user
        return (
            Board.objects.filter(Q(owner=user) | Q(members=user))
            .distinct()
            .select_related('owner')
            .prefetch_related('members', 'tasks__assignee', 'tasks__reviewer', 'tasks__comments')
            .annotate(
                member_count=Count('members', distinct=True),
                ticket_count=Count('tasks', distinct=True),
                tasks_to_do_count=Count('tasks', filter=Q(tasks__status=Task.STATUS_TODO), distinct=True),
                tasks_high_prio_count=Count('tasks', filter=Q(tasks__priority=Task.PRIORITY_HIGH), distinct=True),
            )
        )

    def get_serializer_class(self):
        if self.action in {'create', 'update', 'partial_update'}:
            return BoardWriteSerializer
        return BoardWriteSerializer

    def list(self, request, *args, **kwargs):
        boards = self.get_queryset()
        data = [self._board_summary(board) for board in boards]
        return Response(data)

    def retrieve(self, request, *args, **kwargs):
        board = self.get_object()
        self.check_object_permissions(request, board)
        return Response(self._board_detail(board))

    def create(self, request, *args, **kwargs):
        serializer = BoardWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        board = serializer.save()
        return Response(self._board_summary(board), status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        board = self.get_object()
        self.check_object_permissions(request, board)
        serializer = BoardWriteSerializer(board, data=request.data, partial=kwargs.get('partial', False), context={'request': request})
        serializer.is_valid(raise_exception=True)
        board = serializer.save()
        return Response(self._board_summary(board))

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        board = self.get_object()
        self.check_object_permissions(request, board)
        board.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def get_permissions(self):
        if self.action in {'update', 'partial_update', 'destroy'}:
            return [IsAuthenticated(), IsBoardOwner()]
        if self.action == 'retrieve':
            return [IsAuthenticated(), IsBoardMemberOrOwner()]
        return [IsAuthenticated()]

    def _board_summary(self, board):
        return {
            'id': board.id,
            'title': board.title,
            'member_count': getattr(board, 'member_count', board.members.count()),
            'ticket_count': getattr(board, 'ticket_count', board.tasks.count()),
            'tasks_to_do_count': getattr(board, 'tasks_to_do_count', board.tasks.filter(status=Task.STATUS_TODO).count()),
            'tasks_high_prio_count': getattr(board, 'tasks_high_prio_count', board.tasks.filter(priority=Task.PRIORITY_HIGH).count()),
            'owner_id': board.owner_id,
        }

    def _board_detail(self, board):
        return {
            'id': board.id,
            'title': board.title,
            'owner_id': board.owner_id,
            'members': UserSummarySerializer(board.members.all(), many=True).data,
            'tasks': BoardTaskSerializer(board.tasks.all(), many=True, context={'request': self.request}).data,
        }


class TaskViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = BoardTaskSerializer
    lookup_field = 'pk'

    def get_queryset(self):
        user = self.request.user
        return (
            Task.objects.filter(
                Q(board__owner=user)
                | Q(board__members=user)
                | Q(assignee=user)
                | Q(reviewer=user)
                | Q(created_by=user)
            )
            .distinct()
            .select_related('board', 'assignee', 'reviewer', 'created_by')
            .prefetch_related('comments')
        )

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def get_permissions(self):
        if self.action in {'update', 'partial_update', 'destroy', 'comments'}:
            return [IsAuthenticated(), IsTaskAccessible()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task = serializer.save(created_by=request.user)
        return Response(self.get_serializer(task).data, status=status.HTTP_201_CREATED)

    def retrieve(self, request, *args, **kwargs):
        task = self.get_object()
        self.check_object_permissions(request, task)
        return Response(self.get_serializer(task).data)

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        self.check_object_permissions(request, task)
        serializer = self.get_serializer(task, data=request.data, partial=kwargs.get('partial', False))
        serializer.is_valid(raise_exception=True)
        task = serializer.save()
        return Response(self.get_serializer(task).data)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        self.check_object_permissions(request, task)
        task.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['get'], url_path='assigned-to-me')
    def assigned_to_me(self, request):
        tasks = self.get_queryset().filter(assignee=request.user)
        return Response(self.get_serializer(tasks, many=True).data)

    @action(detail=False, methods=['get'], url_path='reviewing')
    def reviewing(self, request):
        tasks = self.get_queryset().filter(reviewer=request.user)
        return Response(self.get_serializer(tasks, many=True).data)

    @action(detail=True, methods=['get', 'post'], url_path='comments')
    def comments(self, request, pk=None):
        task = self.get_object()
        self.check_object_permissions(request, task)
        if request.method == 'GET':
            comments = task.comments.select_related('author').all()
            return Response(TaskCommentSerializer(comments, many=True).data)
        serializer = TaskCommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = Comment.objects.create(task=task, author=request.user, **serializer.validated_data)
        return Response(TaskCommentSerializer(comment).data, status=status.HTTP_201_CREATED)


class CommentDetailView(APIView):
    permission_classes = [IsAuthenticated, IsTaskAccessible]

    def delete(self, request, task_id, comment_id):
        comment = get_object_or_404(Comment, id=comment_id, task_id=task_id)
        self.check_object_permissions(request, comment.task)
        if comment.author != request.user and comment.task.board.owner != request.user:
            return Response(status=status.HTTP_403_FORBIDDEN)
        comment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
