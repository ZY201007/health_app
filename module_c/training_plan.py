"""
模块C - 训练计划管理服务

功能：
  1. 训练计划自动生成（基于健康档案和运动历史）
  2. 计划列表与详情展示
  3. 计划执行状态管理（进行中/已完成/已放弃）
  4. 训练日打卡与进度追踪
"""

import logging
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional
from dataclasses import dataclass, field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ModuleC.TrainingPlan")


# ============================================================
# 枚举与数据模型
# ============================================================

class ExerciseIntensity(Enum):
    """运动强度"""
    LOW = "low"             # 低强度（热身、拉伸）
    MEDIUM = "medium"       # 中等强度（慢跑、快走）
    HIGH = "high"           # 高强度（间歇跑、HIIT）
    EXTREME = "extreme"     # 极高强度（马拉松配速）


class PlanStatus(Enum):
    """计划状态"""
    ACTIVE = "active"           # 进行中
    COMPLETED = "completed"     # 已完成
    PAUSED = "paused"           # 已暂停
    ABANDONED = "abandoned"     # 已放弃


class PlanType(Enum):
    """计划类型"""
    WEIGHT_LOSS = "weight_loss"         # 减脂计划
    ENDURANCE = "endurance"             # 耐力提升
    SPEED = "speed"                     # 速度训练
    RECOVERY = "recovery"               # 康复训练
    BEGINNER = "beginner"               # 新手入门
    MARATHON = "marathon"               # 马拉松备赛


@dataclass
class TrainingDay:
    """训练日"""
    day_index: int                              # 第N天 (从1开始)
    date: str                                   # 日期 YYYY-MM-DD
    exercise_type: str                          # 运动类型
    target_duration_minutes: int                # 目标时长(分钟)
    target_distance_km: float = 0.0             # 目标距离(km)
    intensity: ExerciseIntensity = ExerciseIntensity.MEDIUM
    description: str = ""                       # 训练说明
    completed: bool = False                     # 是否完成
    actual_duration_minutes: int = 0            # 实际时长
    actual_distance_km: float = 0.0             # 实际距离
    note: str = ""                              # 用户备注


@dataclass
class TrainingPlan:
    """训练计划"""
    plan_id: str
    user_id: str
    plan_name: str
    plan_type: PlanType
    status: PlanStatus
    created_at: datetime
    start_date: str
    end_date: str
    total_days: int
    completed_days: int = 0
    training_days: list[TrainingDay] = field(default_factory=list)
    goal_description: str = ""
    tips: list[str] = field(default_factory=list)

    @property
    def progress_percent(self) -> float:
        """完成进度百分比"""
        if self.total_days == 0:
            return 0.0
        return round(self.completed_days / self.total_days * 100, 1)

    @property
    def remaining_days(self) -> int:
        """剩余训练天数"""
        return self.total_days - self.completed_days


# ============================================================
# 训练计划服务
# ============================================================

class TrainingPlanService:
    """
    训练计划管理服务

    负责生成、查询、执行管理用户的训练计划。
    基于健康档案数据（模块A）和运动历史数据（模块B）生成个性化计划。
    """

    def __init__(self, user_profile_service, exercise_service):
        """
        初始化服务

        Args:
            user_profile_service: IModuleAUserProfile 实例（模块A接口）
            exercise_service: IModuleBExerciseService 实例（模块B接口）
        """
        self._user_service = user_profile_service
        self._exercise_service = exercise_service
        self._plans: dict[str, TrainingPlan] = {}       # plan_id -> TrainingPlan

    # -------- 计划生成 --------

    def generate_plan(self, user_id: str,
                      plan_type: PlanType,
                      start_date: str,
                      total_weeks: int = 4,
                      sessions_per_week: int = 3) -> TrainingPlan:
        """
        自动生成个性化训练计划

        生成策略：
          1. 获取用户健康档案（模块A），确定用户BMI和体能水平
          2. 获取用户运动历史摘要（模块B），了解用户运动习惯
          3. 根据计划类型和用户水平生成适配的训练安排

        Args:
            user_id: 用户ID
            plan_type: 计划类型
            start_date: 开始日期 YYYY-MM-DD
            total_weeks: 总周数
            sessions_per_week: 每周训练次数

        Returns:
            TrainingPlan: 生成的训练计划
        """
        # 获取依赖数据（仅通过接口，不侵入模块A/B内部）
        health = self._user_service.get_health_profile(user_id)
        summary = self._exercise_service.get_exercise_summary(user_id)

        # 基于健康数据和运动历史评估用户水平
        user_level = self._assess_user_level(health, summary)

        # 生成计划名称和描述
        plan_name, goal_desc = self._get_plan_meta(plan_type)

        # 生成训练日安排
        total_days = total_weeks * 7
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        plan_id = self._generate_plan_id(user_id, plan_type)

        training_days = []
        day_index = 0
        for week in range(total_weeks):
            # 每周固定的训练日（周一、周三、周五）
            training_weekdays = self._get_training_weekdays(sessions_per_week)
            for day_offset in training_weekdays:
                day_index += 1
                date = start_dt + timedelta(days=week * 7 + day_offset)
                training_day = self._generate_training_day(
                    day_index, date, plan_type, user_level, week, total_weeks
                )
                training_days.append(training_day)

        plan = TrainingPlan(
            plan_id=plan_id,
            user_id=user_id,
            plan_name=plan_name,
            plan_type=plan_type,
            status=PlanStatus.ACTIVE,
            created_at=datetime.now(),
            start_date=start_date,
            end_date=(start_dt + timedelta(days=total_days - 1)).strftime("%Y-%m-%d"),
            total_days=len(training_days),
            training_days=training_days,
            goal_description=goal_desc,
            tips=self._get_tips(plan_type, health.bmi),
        )

        self._plans[plan_id] = plan
        logger.info(f"生成训练计划: {plan_id}, 类型={plan_type.value}, "
                    f"总训练日={len(training_days)}")
        return plan

    def _assess_user_level(self, health, summary) -> str:
        """
        评估用户运动水平

        依赖模块A的BMI数据和模块B的运动摘要数据，
        但不直接访问两个模块的内部实现。
        """
        bmi = health.bmi if health else 22.0

        if summary.total_sessions == 0:
            return "beginner"
        elif summary.total_sessions < 10:
            return "beginner"
        elif summary.total_sessions < 30:
            return "intermediate"
        else:
            return "advanced"

    def _get_plan_meta(self, plan_type: PlanType) -> tuple[str, str]:
        """获取计划名称和目标描述"""
        meta = {
            PlanType.WEIGHT_LOSS: ("减脂燃脂计划",
                                   "通过科学的有氧+HIIT组合训练，实现健康减脂目标"),
            PlanType.ENDURANCE: ("耐力提升计划",
                                "循序渐进提升心肺耐力和肌肉耐力"),
            PlanType.SPEED: ("速度突破计划",
                            "通过间歇训练和节奏跑提升跑步速度"),
            PlanType.RECOVERY: ("康复恢复计划",
                               "低强度恢复训练，帮助身体逐步适应运动节奏"),
            PlanType.BEGINNER: ("新手入门计划",
                               "零基础友好，从快走到慢跑逐步建立运动习惯"),
            PlanType.MARATHON: ("马拉松备赛计划",
                               "系统性长距离训练，为完赛做好充分准备"),
        }
        return meta.get(plan_type, ("自定义计划", ""))

    def _get_training_weekdays(self, sessions_per_week: int) -> list[int]:
        """获取每周训练日偏移（周一=0, 周日=6）"""
        patterns = {
            2: [0, 3],      # 周一、周四
            3: [0, 2, 4],   # 周一、周三、周五
            4: [0, 2, 4, 5], # 周一、周三、周五、周六
            5: [0, 1, 2, 4, 5],
            6: [0, 1, 2, 3, 4, 5],
        }
        return patterns.get(sessions_per_week, [0, 2, 4])

    def _generate_training_day(self, day_index: int, date: datetime,
                               plan_type: PlanType, level: str,
                               week: int, total_weeks: int) -> TrainingDay:
        """生成单个训练日安排"""
        if plan_type == PlanType.WEIGHT_LOSS:
            if day_index % 2 == 1:
                return TrainingDay(
                    day_index=day_index, date=date.strftime("%Y-%m-%d"),
                    exercise_type="有氧慢跑",
                    target_duration_minutes=30 + min(week, 4) * 5,
                    target_distance_km=3.0 + min(week, 4) * 0.5,
                    intensity=ExerciseIntensity.MEDIUM,
                    description=f"第{week+1}周有氧训练，保持燃脂心率区间"
                )
            else:
                return TrainingDay(
                    day_index=day_index, date=date.strftime("%Y-%m-%d"),
                    exercise_type="HIIT间歇训练",
                    target_duration_minutes=20 + min(week, 4) * 2,
                    intensity=ExerciseIntensity.HIGH,
                    description=f"第{week+1}周高强度间歇，每组30秒冲刺+90秒恢复"
                )

        elif plan_type == PlanType.BEGINNER:
            return TrainingDay(
                day_index=day_index, date=date.strftime("%Y-%m-%d"),
                exercise_type="快走+慢跑交替",
                target_duration_minutes=25 + min(week, 4) * 5,
                target_distance_km=2.0 + min(week, 4) * 0.3,
                intensity=ExerciseIntensity.LOW,
                description=f"第{week+1}周适应训练，走3分钟+慢跑2分钟循环"
            )

        else:
            return TrainingDay(
                day_index=day_index, date=date.strftime("%Y-%m-%d"),
                exercise_type="常规训练",
                target_duration_minutes=30,
                target_distance_km=5.0,
                intensity=ExerciseIntensity.MEDIUM,
                description=f"第{week+1}周常规训练"
            )

    def _get_tips(self, plan_type: PlanType, bmi: float) -> list[str]:
        """根据计划类型和BMI生成训练建议"""
        tips = ["训练前充分热身5-10分钟", "训练后做拉伸放松"]
        if bmi > 25:
            tips.append("当前BMI偏高，建议从低强度开始，关注关节保护")
        elif bmi < 18.5:
            tips.append("当前BMI偏低，注意补充营养，避免过度消耗")
        if plan_type == PlanType.WEIGHT_LOSS:
            tips.append("控制饮食热量摄入，蛋白质摄入不低于1.2g/kg体重")
        return tips

    # -------- 计划查询 --------

    def get_plan_list(self, user_id: str,
                      status: Optional[PlanStatus] = None) -> list[TrainingPlan]:
        """获取用户的训练计划列表，可按状态筛选"""
        plans = [p for p in self._plans.values() if p.user_id == user_id]
        if status:
            plans = [p for p in plans if p.status == status]
        plans.sort(key=lambda p: p.created_at, reverse=True)
        return plans

    def get_plan_detail(self, plan_id: str) -> Optional[TrainingPlan]:
        """获取训练计划详情"""
        return self._plans.get(plan_id)

    def get_active_plan(self, user_id: str) -> Optional[TrainingPlan]:
        """获取用户当前进行中的计划"""
        active = [p for p in self._plans.values()
                  if p.user_id == user_id and p.status == PlanStatus.ACTIVE]
        return active[0] if active else None

    def get_today_training(self, user_id: str) -> Optional[TrainingDay]:
        """获取用户今天的训练安排"""
        plan = self.get_active_plan(user_id)
        if not plan:
            return None
        today = datetime.now().strftime("%Y-%m-%d")
        for day in plan.training_days:
            if day.date == today:
                return day
        return None

    # -------- 计划执行管理 --------

    def complete_training_day(self, plan_id: str, day_index: int,
                              actual_duration: int,
                              actual_distance: float,
                              note: str = "") -> bool:
        """
        完成某一天训练打卡

        Args:
            plan_id: 计划ID
            day_index: 训练日索引
            actual_duration: 实际运动时长(分钟)
            actual_distance: 实际运动距离(km)
            note: 用户备注

        Returns:
            是否打卡成功
        """
        plan = self._plans.get(plan_id)
        if not plan:
            logger.warning(f"计划不存在: {plan_id}")
            return False

        if plan.status != PlanStatus.ACTIVE:
            logger.warning(f"计划非活跃状态: {plan_id}, status={plan.status}")
            return False

        for day in plan.training_days:
            if day.day_index == day_index:
                if day.completed:
                    logger.warning(f"训练日已完成: plan={plan_id}, day={day_index}")
                    return False
                day.completed = True
                day.actual_duration_minutes = actual_duration
                day.actual_distance_km = actual_distance
                day.note = note
                plan.completed_days += 1

                # 检查计划是否全部完成
                if plan.completed_days >= plan.total_days:
                    plan.status = PlanStatus.COMPLETED
                    logger.info(f"计划全部完成: {plan_id}")

                logger.info(f"训练日打卡成功: plan={plan_id}, day={day_index}")
                return True

        logger.warning(f"训练日不存在: plan={plan_id}, day={day_index}")
        return False

    def update_plan_status(self, plan_id: str,
                           new_status: PlanStatus) -> bool:
        """更新计划状态（暂停/恢复/放弃）"""
        plan = self._plans.get(plan_id)
        if not plan:
            return False

        valid_transitions = {
            PlanStatus.ACTIVE: [PlanStatus.PAUSED, PlanStatus.ABANDONED],
            PlanStatus.PAUSED: [PlanStatus.ACTIVE, PlanStatus.ABANDONED],
        }
        allowed = valid_transitions.get(plan.status, [])
        if new_status not in allowed:
            logger.warning(f"无效状态转换: {plan.status} -> {new_status}")
            return False

        plan.status = new_status
        logger.info(f"计划状态更新: {plan_id}, {plan.status.value} -> {new_status.value}")
        return True

    def get_plan_progress(self, plan_id: str) -> Optional[dict]:
        """获取计划执行进度详情"""
        plan = self._plans.get(plan_id)
        if not plan:
            return None

        return {
            "plan_name": plan.plan_name,
            "plan_type": plan.plan_type.value,
            "status": plan.status.value,
            "start_date": plan.start_date,
            "end_date": plan.end_date,
            "total_days": plan.total_days,
            "completed_days": plan.completed_days,
            "remaining_days": plan.remaining_days,
            "progress_percent": plan.progress_percent,
            "completed_list": [
                {"day": d.day_index, "date": d.date, "type": d.exercise_type,
                 "actual_duration": d.actual_duration_minutes,
                 "actual_distance": d.actual_distance_km}
                for d in plan.training_days if d.completed
            ],
            "pending_list": [
                {"day": d.day_index, "date": d.date, "type": d.exercise_type,
                 "target_duration": d.target_duration_minutes}
                for d in plan.training_days if not d.completed
            ],
        }

    @staticmethod
    def _generate_plan_id(user_id: str, plan_type: PlanType) -> str:
        ts = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"plan_{user_id}_{plan_type.value}_{ts}"
