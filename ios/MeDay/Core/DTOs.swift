import Foundation

// MARK: - Unified API Envelope

struct APIEnvelope<T: Decodable>: Decodable {
    let ok: Bool
    let data: T?
    let error: String?
    let code: String?
}

struct HealthDTO: Decodable {
    let status: String
    let service: String
    let version: String
    let dbOk: Bool
    let time: String

    enum CodingKeys: String, CodingKey {
        case status, service, version, time
        case dbOk = "db_ok"
    }
}

// MARK: - Nutrition & Dashboard DTOs

struct TargetDTO: Codable, Equatable {
    let kcal: Double
    let carbG: Double
    let proteinG: Double
    let fatG: Double
    let effectiveDate: String?
    let source: String?

    enum CodingKeys: String, CodingKey {
        case kcal, source
        case carbG = "carb_g"
        case proteinG = "protein_g"
        case fatG = "fat_g"
        case effectiveDate = "effective_date"
    }
}

struct MacroGramsDTO: Codable, Equatable {
    let carb: Double
    let protein: Double
    let fat: Double
}

struct MacroPctDTO: Codable, Equatable {
    let carb: Int
    let protein: Int
    let fat: Int
}

struct DayItemDTO: Codable, Identifiable, Equatable {
    let date: String
    let intakeKcal: Double
    let burnKcal: Double
    let burnRefKcal: Double
    let targetKcal: Double
    let netKcal: Double?
    let heatState: String // "good" | "warn" | "over" | "missing" | "future"
    let isUnusable: Bool
    let isPartial: Bool
    let mealCount: Int
    let mealTypes: [Int]
    let steps: Int
    let restingHr: Int
    let activeKcal: Double
    let sleepSeconds: Int
    let macrosG: MacroGramsDTO

    var id: String { date }

    enum CodingKeys: String, CodingKey {
        case date, steps
        case intakeKcal = "intake_kcal"
        case burnKcal = "burn_kcal"
        case burnRefKcal = "burn_ref_kcal"
        case targetKcal = "target_kcal"
        case netKcal = "net_kcal"
        case heatState = "heat_state"
        case isUnusable = "is_unusable"
        case isPartial = "is_partial"
        case mealCount = "meal_count"
        case mealTypes = "meal_types"
        case restingHr = "resting_hr"
        case activeKcal = "active_kcal"
        case sleepSeconds = "sleep_seconds"
        case macrosG = "macros_g"
    }
}

struct FoodItemDTO: Codable, Identifiable, Equatable {
    let id: Int
    let mealId: Int
    let name: String
    let grams: Double
    let kcal: Double
    let carbKcal: Double
    let proteinKcal: Double
    let fatKcal: Double
    let carbG: Double
    let proteinG: Double
    let fatG: Double

    enum CodingKeys: String, CodingKey {
        case id, name, grams, kcal
        case mealId = "meal_id"
        case carbKcal = "carb_kcal"
        case proteinKcal = "protein_kcal"
        case fatKcal = "fat_kcal"
        case carbG = "carb_g"
        case proteinG = "protein_g"
        case fatG = "fat_g"
    }
}

struct MealDTO: Codable, Identifiable, Equatable {
    let id: Int
    let date: String
    let time: String
    let type: String // "breakfast" | "lunch" | "afternoonTea" | "dinner"
    let typeCode: Int
    let label: String
    let kcal: Double
    let carbG: Double
    let proteinG: Double
    let fatG: Double
    let macroPct: MacroPctDTO
    let foods: [FoodItemDTO]

    enum CodingKeys: String, CodingKey {
        case id, date, time, type, label, kcal, foods
        case typeCode = "type_code"
        case carbG = "carb_g"
        case proteinG = "protein_g"
        case fatG = "fat_g"
        case macroPct = "macro_pct"
    }
}

struct PeriodOverviewDTO: Codable, Equatable {
    let scope: String
    let start: String
    let end: String
    let avgIntakeKcal: Double
    let avgBurnKcal: Double
    let totalNetKcal: Double
    let weightDeltaKg: Double?
    let completeDays: Int
    let days: [DayItemDTO]

    enum CodingKeys: String, CodingKey {
        case scope, start, end, days
        case avgIntakeKcal = "avg_intake_kcal"
        case avgBurnKcal = "avg_burn_kcal"
        case totalNetKcal = "total_net_kcal"
        case weightDeltaKg = "weight_delta_kg"
        case completeDays = "complete_days"
    }
}

struct CalendarMonthDTO: Codable, Equatable {
    let month: String
    let goodDays: Int
    let overDays: Int
    let complianceRatePct: Int
    let days: [DayItemDTO]

    enum CodingKeys: String, CodingKey {
        case month, days
        case goodDays = "good_days"
        case overDays = "over_days"
        case complianceRatePct = "compliance_rate_pct"
    }
}

struct WeightPointDTO: Codable, Identifiable, Equatable {
    let date: String
    let time: String
    let kg: Double
    let ma7Kg: Double
    let source: String

    var id: String { date }

    enum CodingKeys: String, CodingKey {
        case date, time, kg, source
        case ma7Kg = "ma7_kg"
    }
}

struct BmiDTO: Codable, Equatable {
    let value: Double?
    let zone: String // "under" | "normal" | "over" | "obese" | "unknown"
    let label: String
}

struct WeightsSummaryDTO: Codable, Equatable {
    let latestKg: Double?
    let targetKg: Double
    let remainingKg: Double?
    let periodDeltaKg: Double?
    let bmi: BmiDTO
    let series: [WeightPointDTO]

    enum CodingKeys: String, CodingKey {
        case bmi, series
        case latestKg = "latest_kg"
        case targetKg = "target_kg"
        case remainingKg = "remaining_kg"
        case periodDeltaKg = "period_delta_kg"
    }
}

struct AcwrDTO: Codable, Equatable {
    let value: Double?
    let acute7: Double?
    let chronicWeekly: Double?
    let coverageDays: Int?
}

struct GarminStatusDTO: Codable, Equatable {
    let userName: String?
    let lastSyncAt: String?
    let tokenStatus: String
    let lastError: String?
    let acwr: AcwrDTO?

    enum CodingKeys: String, CodingKey {
        case acwr
        case userName = "user_name"
        case lastSyncAt = "last_sync_at"
        case tokenStatus = "token_status"
        case lastError = "last_error"
    }
}

struct DashboardDTO: Codable, Equatable {
    let today: String
    let viewedDate: String
    let calibratedAvgBurn7d: Double
    let target: TargetDTO
    let day: DayItemDTO
    let meals: [MealDTO]
    let period: PeriodOverviewDTO
    let calendar: CalendarMonthDTO
    let weights: WeightsSummaryDTO
    let garmin: GarminStatusDTO

    enum CodingKeys: String, CodingKey {
        case today, target, day, meals, period, calendar, weights, garmin
        case viewedDate = "viewed_date"
        case calibratedAvgBurn7d = "calibrated_avg_burn_7d"
    }
}

// MARK: - Profile DTO

struct ScheduledTargetDTO: Codable, Equatable {
    let id: Int?
    let effectiveDate: String
    let kcal: Double
    let carbG: Double
    let proteinG: Double
    let fatG: Double
    let note: String?

    enum CodingKeys: String, CodingKey {
        case id, kcal, note
        case effectiveDate = "effective_date"
        case carbG = "carb_g"
        case proteinG = "protein_g"
        case fatG = "fat_g"
    }
}

struct ProfileDTO: Codable, Equatable {
    let base: TargetDTO
    let todayEffective: TargetDTO
    let heightCm: Double
    let targetWeightKg: Double
    let scheduled: ScheduledTargetDTO?

    enum CodingKeys: String, CodingKey {
        case base, scheduled
        case todayEffective = "today_effective"
        case heightCm = "height_cm"
        case targetWeightKg = "target_weight_kg"
    }
}

// MARK: - Training DTOs

struct WorkoutWeekSummaryDTO: Codable, Equatable {
    let count: Int
    let totalKcal: Double
    let totalDurationSeconds: Int
    let totalDistanceKm: Double
    let avgHr: Int
    let acwr: AcwrDTO?

    enum CodingKeys: String, CodingKey {
        case count, acwr
        case totalKcal = "total_kcal"
        case totalDurationSeconds = "total_duration_seconds"
        case totalDistanceKm = "total_distance_km"
        case avgHr = "avg_hr"
    }
}

struct WorkoutDTO: Codable, Identifiable, Equatable {
    let id: Int
    let remoteId: Int?
    let startedAt: String
    let title: String
    let workoutType: Int
    let workoutTypeName: String
    let distanceKm: Double
    let durationSeconds: Int
    let movingSeconds: Int
    let avgPaceSecKm: Int
    let kcal: Double
    let avgHr: Int
    let maxHr: Int
    let trainingLoad: Double
    let teLabel: String
    let hasDetailCache: Bool

    enum CodingKeys: String, CodingKey {
        case id, title, kcal
        case remoteId = "remote_id"
        case startedAt = "started_at"
        case workoutType = "workout_type"
        case workoutTypeName = "workout_type_name"
        case distanceKm = "distance_km"
        case durationSeconds = "duration_seconds"
        case movingSeconds = "moving_seconds"
        case avgPaceSecKm = "avg_pace_sec_km"
        case avgHr = "avg_hr"
        case maxHr = "max_hr"
        case trainingLoad = "training_load"
        case teLabel = "te_label"
        case hasDetailCache = "has_detail_cache"
    }
}

struct WorkoutsResponseDTO: Codable, Equatable {
    let weekSummary: WorkoutWeekSummaryDTO
    let items: [WorkoutDTO]

    enum CodingKeys: String, CodingKey {
        case items
        case weekSummary = "week_summary"
    }
}

struct WorkoutDetailSummaryDTO: Codable, Equatable {
    let movingS: Int
    let elapsedS: Int
    let te: Double
    let teAnaerobic: Double
    let teLabel: String
    let load: Double
    let tempC: Double
    let avgHr: Int
    let maxHr: Int
    let kcal: Int
    let distanceM: Double
    let bodyBatteryDelta: Int
    let recoveryScore: Int?

    enum CodingKeys: String, CodingKey {
        case te, load, kcal
        case movingS = "moving_s"
        case elapsedS = "elapsed_s"
        case teAnaerobic = "te_anaerobic"
        case teLabel = "te_label"
        case tempC = "temp_c"
        case avgHr = "avg_hr"
        case maxHr = "max_hr"
        case distanceM = "distance_m"
        case bodyBatteryDelta = "body_battery_delta"
        case recoveryScore = "recovery_score"
    }
}

struct KmSplitDTO: Codable, Identifiable, Equatable {
    let km: Int
    let seconds: Int
    let avgHr: Int

    var id: Int { km }

    enum CodingKeys: String, CodingKey {
        case km, seconds
        case avgHr = "avg_hr"
    }
}

struct HrZoneDTO: Codable, Identifiable, Equatable {
    let zone: Int
    let secs: Double
    let low: Int
    let pct: Int

    var id: Int { zone }
}

struct WorkoutDetailPayloadDTO: Codable, Equatable {
    let summary: WorkoutDetailSummaryDTO
    let hrStep: Int
    let hr: [Int]
    let kmSplits: [KmSplitDTO]
    let zones: [HrZoneDTO]

    enum CodingKeys: String, CodingKey {
        case summary, hr, zones
        case hrStep = "hr_step"
        case kmSplits = "km_splits"
    }
}

struct WorkoutDetailResponseDTO: Codable, Equatable {
    let workout: WorkoutDTO
    let detail: WorkoutDetailPayloadDTO?
    let cached: Bool
}

struct GarminSyncResultDTO: Codable, Equatable {
    let ok: Bool?
    let skipped: Bool?
    let reason: String?
    let summary: String?
}
