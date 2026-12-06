\set ON_ERROR_STOP on
BEGIN;
CREATE TABLE company_staff (employee_id integer PRIMARY KEY, name text, department text, salary numeric);
\copy company_staff FROM '/seed/company_staff.csv' WITH (FORMAT csv, HEADER true)
CREATE TABLE departments (id integer PRIMARY KEY, name text UNIQUE);
INSERT INTO departments (id, name)
SELECT row_number() OVER (ORDER BY department), department FROM (SELECT DISTINCT department FROM company_staff) d;
CREATE TABLE office_locations (id integer PRIMARY KEY, city text);
INSERT INTO office_locations VALUES (1, '南京'), (2, '上海'), (3, '广州'), (4, '深圳');
CREATE TABLE regions (id integer PRIMARY KEY, name text);
INSERT INTO regions VALUES (1, '华东'), (2, '华南'), (3, '华北');
CREATE TABLE employees (
    id integer PRIMARY KEY, name text, department_id integer REFERENCES departments,
    compensation numeric, hired_on date, left_on date, manager_id integer,
    level text, office_id integer REFERENCES office_locations, telephone text
);
INSERT INTO employees
SELECT s.employee_id, s.name, d.id, s.salary, DATE '2013-01-01' + (s.employee_id * 311 % 4850),
       CASE WHEN s.employee_id % 7 = 0 THEN DATE '2025-05-01' END,
       CASE WHEN s.employee_id % 11 <> 0 THEN 1 END,
       (ARRAY['Junior', 'Senior', 'Lead'])[1 + s.employee_id % 3],
       1 + s.employee_id % 4, 'DEMO-' || s.employee_id
FROM company_staff s JOIN departments d ON s.department = d.name;
CREATE TABLE performance_reviews (employee_id integer REFERENCES employees, reviewed_on date, rating text);
INSERT INTO performance_reviews
SELECT id, DATE '2026-08-01', (ARRAY['B','A','A+','C'])[1 + id % 4] FROM employees;
CREATE TABLE travel_expenses (employee_id integer REFERENCES employees, expense_date date, amount numeric);
INSERT INTO travel_expenses
SELECT id, DATE '2024-01-01' + ((id * 213 + day) % 900), ((id * 175 + day) % 2000) + 10
FROM employees CROSS JOIN generate_series(1, 3) AS day;
CREATE TABLE projects (id integer PRIMARY KEY, completion_percent integer);
INSERT INTO projects SELECT n, n * 13 % 100 FROM generate_series(1, 20) n;
CREATE TABLE project_assignments (
    project_id integer REFERENCES projects, employee_id integer REFERENCES employees, role text
);
INSERT INTO project_assignments
SELECT p.id, e.id, CASE WHEN (p.id + e.id) % 2 = 0 THEN 'manager' ELSE 'member' END
FROM projects p JOIN employees e ON (p.id + e.id) % 7 = 0 AND e.id <= 15;
CREATE TABLE training_records (employee_id integer REFERENCES employees, passed boolean);
INSERT INTO training_records SELECT id, (id + n) % 4 <> 0 FROM employees CROSS JOIN generate_series(1, 3) n;
CREATE TABLE sales_orders (id integer PRIMARY KEY, department_id integer REFERENCES departments,
    region_id integer REFERENCES regions, ordered_on date, amount numeric);
INSERT INTO sales_orders
SELECT n, (SELECT id FROM departments WHERE name = 'Sales'), 1 + n % 3,
       DATE '2025-08-01' + n * 11 % 230, 100 + n * 49 % 2000 FROM generate_series(1, 160) n;
CREATE TABLE salary_history (employee_id integer REFERENCES employees, changed_on date, amount numeric);
INSERT INTO salary_history SELECT id, DATE '2022-01-01' + id * 100 % 1500, compensation FROM employees WHERE id % 3 = 0;
CREATE TABLE promotion_records (employee_id integer REFERENCES employees, promoted_on date);
INSERT INTO promotion_records SELECT id, DATE '2022-01-01' + id * 137 % 1500 FROM employees WHERE id % 4 = 0;
CREATE TABLE payroll_records (employee_id integer REFERENCES employees, paid_on date, bonus numeric);
INSERT INTO payroll_records SELECT id, DATE '2026-01-01', 500 + id * 125 % 8000 FROM employees;
CREATE ROLE agent_reader LOGIN PASSWORD 'agent_reader_demo';
ALTER ROLE agent_reader SET default_transaction_read_only = on;
ALTER ROLE agent_reader SET statement_timeout = '12s';
ALTER ROLE agent_reader SET idle_in_transaction_session_timeout = '15s';
REVOKE TEMPORARY, CREATE ON DATABASE enterprise_db FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE enterprise_db TO agent_reader;
GRANT USAGE ON SCHEMA public TO agent_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO agent_reader;
COMMENT ON TABLE company_staff IS '员工花名册，包含工号、姓名、部门和薪资。Employee roster with department and salary.';
COMMENT ON TABLE departments IS '部门字典，包含研发 Engineering、销售 Sales 等业务部门。Department names and identifiers.';
COMMENT ON TABLE office_locations IS '办公地点与所属城市。Office locations and cities.';
COMMENT ON TABLE regions IS '销售区域和地区名称，包含华东、华南、华北。Geographic sales regions.';
COMMENT ON TABLE employees IS '员工主档，包含岗位职级、部门、薪酬、入职与离职日期、主管、办公地点和联系电话。Employee employment and compensation details.';
COMMENT ON TABLE performance_reviews IS '员工绩效考核日期和评级。Employee performance review dates and ratings.';
COMMENT ON TABLE travel_expenses IS '员工出差报销明细，包含出差报销日期和金额。Employee travel reimbursements and amounts.';
COMMENT ON TABLE projects IS '项目基础资料和完成进度百分比。Project completion progress.';
COMMENT ON TABLE project_assignments IS '员工项目分工与角色，包括项目经理。Employee project assignments and manager roles.';
COMMENT ON TABLE training_records IS '员工培训参加记录和是否通过。Employee training records and pass flags.';
COMMENT ON TABLE sales_orders IS '销售订单及其部门、区域、订单日期和营业额。Sales orders by department, region and date.';
COMMENT ON TABLE salary_history IS '员工调薪历史，包含调薪时间与金额。Employee salary changes and dates.';
COMMENT ON TABLE promotion_records IS '员工晋升与升职记录。Employee promotion history.';
COMMENT ON TABLE payroll_records IS '员工奖金发放记录，包含日期和奖金金额。Employee bonus payouts.';
COMMIT;
