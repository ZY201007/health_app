"""
模块C - 统一对外门面 (Facade)

模块C对外提供的全部接口，供应用层调用。
内部组合 HealthSyncService、TrainingPlanService、AchievementService。
"""

import logging
from typing import Optional

from .health_sync import (
    HealthSyncService, SyncSourceType, SyncStatus, SyncConfig,
    SyncRecord, SyncedHealthData, RetryPolicy,
    SyncNetworkError, SyncAuthError, SyncDataParseError,
)
from .training_plan import (
    TrainingPlanService, TrainingPlan, TrainingDay,
    PlanType, PlanStatus, ExerciseIntensity,
)
from .achievement import (
    AchievementService, AchievementSummary, AchievementBadge, Achievement,
    PosterConfig, ShareResult, SharePlatform,
    ShareNetworkError, SharePermissionError, PosterGenerationError,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ModuleC.Facade")


class ModuleCFacade:
    """
    模块C统一门面

    对外提供三个子服务的全部能力：
      - 健康数据同步
      - 训练计划管理
      - 成就分享

    依赖注入要求：
      - user_profile_service: IModuleAUserProfile（模块A接口实现）
      - exercise_service: IModuleBExerciseService（模块B接口实现）
    """

    def __init__(self, user_profile_service, exercise_service):
        """
        初始化模块C

        Args:
            user_profile_service: 实现 IModuleAUserProfile 的对象
            exercise_service: 实现 IModuleBExerciseService 的对象
        """
        self.health_sync = HealthSyncService(user_profile_service, exercise_service)
        self.training_plan = TrainingPlanService(user_profile_service, exercise_service)
        self.achievement = AchievementService(user_profile_service, exercise_service)

        self._user_service = user_profile_service
        self._exercise_service = exercise_service
        logger.info("模块C初始化完成")

    # ================================================================
    # 便捷方法：一键生成完整用户报告
    # ================================================================

    def generate_user_report(self, user_id: str) -> dict:
        """
        生成用户完整健康运动报告（聚合三个子模块的数据）

        Returns:
            包含同步状态、训练计划进度、成绩摘要的综合报告
        """
        user = self._user_service.get_user_profile()
        health = self._user_service.get_health_profile(user_id)

        # 同步状态
        sync_sources = self.health_sync.get_sync_sources(user_id)
        sync_status = {
            s.source_type.value: self.health_sync.get_sync_status(user_id, s.source_type).value
            for s in sync_sources
        }

        # 训练计划
        active_plan = self.training_plan.get_active_plan(user_id)
        plan_info = None
        if active_plan:
            plan_info = {
                "plan_name": active_plan.plan_name,
                "plan_type": active_plan.plan_type.value,
                "status": active_plan.status.value,
                "progress": active_plan.progress_percent,
                "completed_days": active_plan.completed_days,
                "total_days": active_plan.total_days,
            }

        # 成绩摘要
        summary = self.achievement.generate_summary(user_id)
        new_badge_count = self.achievement.get_new_badge_count(user_id)

        return {
            "user_id": user_id,
            "nickname": user.nickname,
            "bmi": health.bmi if health else 0.0,
            "sync": {
                "sources_count": len(sync_sources),
                "status": sync_status,
            },
            "training_plan": plan_info,
            "achievement": {
                "total_distance_km": summary.total_distance_km,
                "total_duration_hours": summary.total_duration_hours,
                "total_calories": summary.total_calories,
                "total_sessions": summary.total_sessions,
                "best_pace": summary.best_pace,
                "longest_distance_km": summary.longest_distance_km,
                "current_streak_days": summary.current_streak_days,
                "badges_count": len(summary.badges),
                "new_badges_count": new_badge_count,
            },
            "generated_at": summary.generated_at.isoformat(),
        }
