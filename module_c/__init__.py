"""
模块C：健康数据同步 + 训练计划 + 成就分享

对外接口：
  - IModuleCHealthSync   : 健康数据同步接口
  - IModuleCTrainingPlan : 训练计划管理接口
  - IModuleCAchievement  : 成就分享接口

依赖：
  - IModuleAUserProfile (模块A) : 用户资料、健康档案、BMI
  - IModuleBExerciseService (模块B) : 运动成绩摘要、历史记录

约束：不得反向侵入模块A和模块B的内部实现
"""

from .health_sync import HealthSyncService
from .training_plan import TrainingPlanService
from .achievement import AchievementService
from .module_c_facade import ModuleCFacade

__all__ = [
    "HealthSyncService",
    "TrainingPlanService",
    "AchievementService",
    "ModuleCFacade",
]
