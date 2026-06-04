"""
Mock 服务实现 —— 为测试模块C提供模块A和模块B的假实现

模块C仅通过接口消费数据，不侵入模块A/B内部。
这些Mock类仅用于单元测试和联合调试。
"""

from datetime import datetime, timedelta
from typing import Optional
from common.interfaces import (
    IModuleAUserProfile, IModuleBExerciseService,
    UserProfile, HealthProfile, ExerciseSummary,
    ExerciseRecord, ExerciseState, GPSPoint,
)


class MockModuleA(IModuleAUserProfile):
    """模块A的Mock实现"""

    def __init__(self, user_id: str = "test_user_001"):
        self._user_id = user_id
        self._profile = UserProfile(
            user_id=user_id,
            nickname="测试用户",
            avatar_url="https://example.com/avatar/test.png",
            gender="male",
            birth_date=datetime(1995, 6, 15),
            phone="13800138000",
        )
        self._health = HealthProfile(
            user_id=user_id,
            height_cm=175.0,
            weight_kg=72.5,
            bmi=23.67,
            medical_history=["无重大病史"],
            allergies=["花粉过敏"],
            blood_type="A",
            heart_rate_rest=68,
        )

    def get_user_id(self) -> str:
        return self._user_id

    def get_user_profile(self) -> UserProfile:
        return self._profile

    def get_health_profile(self, user_id: str) -> HealthProfile:
        return self._health

    def get_bmi(self, user_id: str) -> float:
        return self._health.bmi


class MockModuleB(IModuleBExerciseService):
    """模块B的Mock实现"""

    def __init__(self, user_id: str = "test_user_001"):
        self._user_id = user_id
        self._records = self._generate_records()
        self._current_state = ExerciseState(is_exercising=False, is_paused=False)

    def _generate_records(self) -> list[ExerciseRecord]:
        now = datetime.now()
        types_data = [
            ("跑步", 5000, 1800, 350),
            ("跑步", 3200, 1200, 220),
            ("骑行", 15000, 3600, 600),
            ("跑步", 8000, 2700, 480),
            ("快走", 3000, 1500, 180),
        ]
        records = []
        for i, (typ, dist, dur, cal) in enumerate(types_data):
            start = now - timedelta(days=i * 2, hours=i)
            pace = (dur / 60) / (dist / 1000)
            records.append(ExerciseRecord(
                record_id=f"rec_{i:03d}",
                user_id=self._user_id,
                exercise_type=typ,
                start_time=start,
                end_time=start + timedelta(seconds=dur),
                duration_seconds=dur,
                distance_meters=dist,
                calories=cal,
                avg_pace=round(pace, 1),
            ))
        return records

    def get_exercise_summary(self, user_id: str,
                             start_date=None, end_date=None) -> ExerciseSummary:
        total_dist = sum(r.distance_meters for r in self._records)
        total_dur = sum(r.duration_seconds for r in self._records)
        total_cal = sum(r.calories for r in self._records)
        return ExerciseSummary(
            user_id=user_id,
            total_duration_seconds=total_dur,
            total_distance_meters=total_dist,
            total_calories=total_cal,
            total_sessions=len(self._records),
            avg_heart_rate=135,
            period_start=start_date,
            period_end=end_date,
        )

    def get_exercise_history(self, user_id: str, page=1, page_size=20) -> list[ExerciseRecord]:
        start = (page - 1) * page_size
        return self._records[start:start + page_size]

    def get_current_exercise_state(self, user_id: str) -> ExerciseState:
        return self._current_state

    def simulate_exercising(self):
        """模拟正在运动中"""
        self._current_state = ExerciseState(
            is_exercising=True, is_paused=False,
            current_type="跑步", elapsed_seconds=300,
        )

    def simulate_paused(self):
        """模拟运动暂停中"""
        self._current_state = ExerciseState(
            is_exercising=True, is_paused=True,
            current_type="跑步", elapsed_seconds=600,
        )
