"""
模块间接口边界规范

模块间依赖关系：
  模块C 依赖 模块A（健康档案数据）+ 模块B（成绩摘要数据）
  模块C 不得反向侵入模块A和模块B的内部实现

接口设计原则：
  模块C仅通过以下接口契约获取依赖数据，不对模块A/B内部实现做任何假设
"""

from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime


# ============================================================
# 模块A 对外接口 —— 由模块A团队实现，模块C仅消费
# ============================================================

class IModuleAUserProfile(ABC):
    """模块A对外暴露：用户账户 + 健康档案数据接口"""

    @abstractmethod
    def get_user_id(self) -> str:
        """获取当前登录用户的唯一标识"""
        pass

    @abstractmethod
    def get_user_profile(self) -> "UserProfile":
        """获取用户基础资料（昵称、头像、性别、出生日期等）"""
        pass

    @abstractmethod
    def get_health_profile(self, user_id: str) -> "HealthProfile":
        """获取健康档案（身高、体重、BMI、病史等）"""
        pass

    @abstractmethod
    def get_bmi(self, user_id: str) -> float:
        """获取用户最新BMI值"""
        pass


# ============================================================
# 模块B 对外接口 —— 由模块B团队实现，模块C仅消费
# ============================================================

class IModuleBExerciseService(ABC):
    """模块B对外暴露：运动成绩摘要 + 运动历史记录接口"""

    @abstractmethod
    def get_exercise_summary(self, user_id: str,
                             start_date: Optional[datetime] = None,
                             end_date: Optional[datetime] = None) -> "ExerciseSummary":
        """获取运动成绩摘要（总运动时长、总距离、总卡路里等）"""
        pass

    @abstractmethod
    def get_exercise_history(self, user_id: str,
                             page: int = 1,
                             page_size: int = 20) -> list["ExerciseRecord"]:
        """分页获取运动历史记录"""
        pass

    @abstractmethod
    def get_current_exercise_state(self, user_id: str) -> "ExerciseState":
        """查询当前运动状态（空闲/运动中/暂停中）"""
        pass


# ============================================================
# 数据模型定义
# ============================================================

@dataclass
class UserProfile:
    """用户基础资料"""
    user_id: str
    nickname: str
    avatar_url: str
    gender: str                    # "male" / "female" / "other"
    birth_date: datetime
    phone: str
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class HealthProfile:
    """健康档案"""
    user_id: str
    height_cm: float               # 身高(cm)
    weight_kg: float               # 体重(kg)
    bmi: float                     # 自动计算
    medical_history: list[str] = field(default_factory=list)
    allergies: list[str] = field(default_factory=list)
    blood_type: str = ""
    heart_rate_rest: int = 0       # 静息心率(bpm)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass
class ExerciseSummary:
    """运动成绩摘要（模块B提供）"""
    user_id: str
    total_duration_seconds: int
    total_distance_meters: float
    total_calories: float
    total_sessions: int
    avg_heart_rate: int = 0
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None


@dataclass
class ExerciseRecord:
    """单次运动记录"""
    record_id: str
    user_id: str
    exercise_type: str
    start_time: datetime
    end_time: datetime
    duration_seconds: int
    distance_meters: float
    calories: float
    avg_pace: float                # 平均配速 (min/km)
    gps_track: list["GPSPoint"] = field(default_factory=list)


@dataclass
class ExerciseState:
    """当前运动状态"""
    is_exercising: bool
    is_paused: bool
    current_type: str = ""
    elapsed_seconds: int = 0
    current_distance_meters: float = 0.0


@dataclass
class GPSPoint:
    """GPS轨迹点"""
    latitude: float
    longitude: float
    altitude: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    accuracy: float = 0.0          # 精度(m)
    speed: float = 0.0             # 瞬时速度(m/s)
