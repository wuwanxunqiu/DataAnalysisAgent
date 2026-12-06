"""Reference SQL for the original ten SQL tasks on the bundled demo database."""
REFERENCE = {
    "A01": """SELECT avg(e.compensation)
              FROM employees e JOIN departments d ON d.id=e.department_id
              WHERE d.name='Engineering' AND e.left_on IS NULL""",
    "A02": """SELECT count(DISTINCT e.id)
              FROM employees e JOIN performance_reviews r ON r.employee_id=e.id
              WHERE e.hired_on >= DATE '2025-01-01' AND r.rating IN ('A','A+')""",
    "A03": """SELECT l.city, count(*) AS n FROM employees e JOIN office_locations l ON l.id=e.office_id
              WHERE e.left_on IS NULL GROUP BY l.city ORDER BY n DESC, l.city""",
    "A04": "SELECT max(compensation)-min(compensation) FROM employees WHERE left_on IS NULL",
    "A05": "SELECT name FROM employees WHERE left_on IS NULL AND manager_id IS NULL",
    "B01": """SELECT d.name, sum(t.amount) AS total FROM employees e
              JOIN departments d ON d.id=e.department_id JOIN travel_expenses t ON t.employee_id=e.id
              WHERE t.expense_date >= DATE '2025-01-01' AND t.expense_date < DATE '2026-01-01'
              GROUP BY d.name ORDER BY total DESC, d.name LIMIT 1""",
    "B02": """SELECT e.name, e.telephone FROM employees e
              JOIN project_assignments a ON a.employee_id=e.id JOIN projects p ON p.id=a.project_id
              WHERE a.role='manager' AND p.completion_percent < 50
              GROUP BY e.id HAVING count(DISTINCT p.id)>=2""",
    "B03": """SELECT e.level, avg(CASE WHEN t.passed THEN 1.0 ELSE 0 END)
              FROM employees e JOIN training_records t ON t.employee_id=e.id
              GROUP BY e.level ORDER BY e.level""",
    "B04": """WITH totals AS (
                SELECT sum(o.amount) AS total FROM sales_orders o
                JOIN departments d ON d.id=o.department_id JOIN regions r ON r.id=o.region_id
                WHERE d.name='Sales' AND r.name IN ('华东','华南')
                  AND o.ordered_on>=DATE '2025-10-01' AND o.ordered_on<DATE '2026-01-01'
                GROUP BY r.name)
              SELECT max(total)-min(total) FROM totals""",
    "B05": """SELECT e.name FROM employees e
              WHERE e.left_on IS NULL AND e.hired_on <= DATE '2021-12-04'
              AND NOT EXISTS (SELECT 1 FROM salary_history s WHERE s.employee_id=e.id
                  AND s.changed_on BETWEEN DATE '2023-12-04' AND DATE '2026-12-04')
              AND NOT EXISTS (SELECT 1 FROM promotion_records p WHERE p.employee_id=e.id
                  AND p.promoted_on BETWEEN DATE '2023-12-04' AND DATE '2026-12-04')""",
}

TASK_CLARIFICATIONS = {
    "A01": "研发部门使用部门名 Engineering，仅计算在职员工。",
    "A02": "包含 2025 年，A 以上包含 A 与 A+，按员工去重。",
    "A03": "同人数按城市名升序。",
    "A04": "仅计算在职员工。",
    "B02": "项目经理由 project_assignments.role='manager' 定义。",
    "B03": "以培训记录为分母，输出 0–1 比率，按职级字符串升序。",
    "B04": "去年指 2025 年，华东和华南取各自总额后计算差值。",
    "B05": "以 2026-12-04 为观察日，仅返回符合条件的在职员工姓名。",
}

ORDERED_CASES = {"A03", "B01", "B03"}

# These queries establish a frozen experience corpus, with intents distinct from eval cases.
EXPERIENCE_SEEDS = [
    ("各部门在职员工最高薪资", "SELECT d.name, max(e.compensation) FROM employees e JOIN departments d ON d.id=e.department_id WHERE e.left_on IS NULL GROUP BY d.name"),
    ("每个办公城市发放的奖金合计", "SELECT l.city, sum(p.bonus) FROM payroll_records p JOIN employees e ON e.id=p.employee_id JOIN office_locations l ON l.id=e.office_id GROUP BY l.city"),
    ("计算历年培训记录数量，按员工职级统计", "SELECT e.level, count(*) FROM employees e JOIN training_records t ON t.employee_id=e.id GROUP BY e.level"),
    ("统计每个地区 2025 年度销售单数", "SELECT r.name, count(*) FROM sales_orders o JOIN regions r ON r.id=o.region_id WHERE o.ordered_on BETWEEN DATE '2025-01-01' AND DATE '2025-12-31' GROUP BY r.name"),
    ("列出每位项目经理负责的项目数量", "SELECT employee_id, count(DISTINCT project_id) FROM project_assignments WHERE role='manager' GROUP BY employee_id"),
]
