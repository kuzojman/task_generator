-- 001-exponential-update.sql
-- Обновление url для реализованных семейств показательных уравнений.
-- Формат: equations.exponential_equations||<функция_семьи> (без $$прототипа).
-- НЕ ВЫПОЛНЯТЬ в рамках планирования. Задача № 14027 (url уже заполнен) не затрагивается.
-- Нереализованные подтипы (18 записей) не включены.

-- common_base_equation: 25 задач
UPDATE tasks SET url = 'equations.exponential_equations||common_base_equation' WHERE id IN (3705, 3706, 3719, 3721, 3743, 3746, 3748, 3827, 7572, 7573, 7575, 7595, 7608, 7704, 13896);
UPDATE tasks SET url = 'equations.exponential_equations||common_base_equation' WHERE id IN (13897, 13898, 13909, 13914, 13916, 13917, 13921, 13937, 13938, 13939);

-- conjugate_base_equation: 4 задач
UPDATE tasks SET url = 'equations.exponential_equations||conjugate_base_equation' WHERE id IN (7648, 7649, 7650, 7651);

-- factor_common_power_equation: 22 задач
UPDATE tasks SET url = 'equations.exponential_equations||factor_common_power_equation' WHERE id IN (3691, 3692, 3693, 3694, 3731, 3733, 3801, 7563, 7600, 7603, 7676, 7677, 7693, 13859, 13860);
UPDATE tasks SET url = 'equations.exponential_equations||factor_common_power_equation' WHERE id IN (13861, 13901, 13904, 13971, 13972, 13974, 14005);

-- factor_grouping_roots_sum_equation: 4 задач
UPDATE tasks SET url = 'equations.exponential_equations||factor_grouping_roots_sum_equation' WHERE id IN (68740, 68766, 68792, 68844);

-- grouping_multi_base_equation: 15 задач
UPDATE tasks SET url = 'equations.exponential_equations||grouping_multi_base_equation' WHERE id IN (3753, 3754, 3755, 3756, 3757, 3759, 3763, 7623, 7631, 7635, 13906, 13923, 13924, 13932, 13951);

-- homogeneous_equation: 9 задач
UPDATE tasks SET url = 'equations.exponential_equations||homogeneous_equation' WHERE id IN (3848, 3853, 7719, 7722, 14018, 14020, 14023, 14025, 14032);

-- rational_exponent_equation: 3 задач
UPDATE tasks SET url = 'equations.exponential_equations||rational_exponent_equation' WHERE id IN (3740, 7569, 13913);

-- reciprocal_base_equation: 13 задач
UPDATE tasks SET url = 'equations.exponential_equations||reciprocal_base_equation' WHERE id IN (3665, 3666, 3675, 3716, 3736, 7582, 7583, 13880, 13883, 13884, 13885, 13886, 13910);

-- root_power_equation: 4 задач
UPDATE tasks SET url = 'equations.exponential_equations||root_power_equation' WHERE id IN (3718, 13889, 13892, 13895);

-- simple_power_equation: 163 задач
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (3667, 3668, 3679, 7536, 7545, 7547, 7551, 7556, 7588, 9315, 9379, 13725, 13833, 13834, 13836);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (13841, 13842, 13843, 13845, 13848, 13849, 13852, 13853, 13856, 13857, 13858, 13873, 13985, 64123, 64141);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (64159, 64177, 64195, 64213, 64231, 64249, 64267, 64285, 64303, 64321, 64339, 64357, 64375, 64393, 64411);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (64429, 64447, 64465, 64483, 64501, 64519, 64555, 64573, 64591, 64609, 64627, 64645, 64663, 64681, 64699);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (64717, 64735, 64753, 64771, 64789, 64807, 64825, 64843, 64861, 64879, 64897, 64915, 64933, 64951, 64969);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (64987, 65005, 65023, 65041, 65059, 65077, 65095, 65113, 65131, 65149, 65167, 65185, 65203, 65221, 65239);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (65257, 65275, 65293, 65311, 65329, 65347, 65365, 65383, 65401, 65419, 65437, 65455, 65473, 65491, 65509);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (65527, 65545, 65563, 65581, 65599, 65617, 65635, 65653, 65671, 65689, 65707, 65725, 65743, 65761, 66147);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (66167, 66187, 66207, 66227, 66247, 66267, 66287, 66627, 66647, 66667, 66687, 66707, 66727, 66747, 67065);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (67083, 67101, 67119, 67137, 67155, 67173, 67191, 67209, 67227, 67245, 67263, 67281, 67299, 67317, 67335);
UPDATE tasks SET url = 'equations.exponential_equations||simple_power_equation' WHERE id IN (68217, 68235, 68253, 68271, 68289, 68325, 68343, 68361, 68379, 68397, 68415, 68433, 68451);

-- substitution_quadratic_equation: 26 задач
UPDATE tasks SET url = 'equations.exponential_equations||substitution_quadratic_equation' WHERE id IN (3728, 3795, 3823, 3825, 7654, 7658, 7659, 7667, 7682, 7683, 7687, 7694, 13954, 13955, 13956);
UPDATE tasks SET url = 'equations.exponential_equations||substitution_quadratic_equation' WHERE id IN (13963, 13968, 13978, 13979, 13980, 13983, 13987, 13990, 13991, 13998, 14001);

-- substitution_rational_equation: 4 задач
UPDATE tasks SET url = 'equations.exponential_equations||substitution_rational_equation' WHERE id IN (3828, 7690, 13984, 13994);

-- substitution_roots_aggregate_equation: 6 задач
UPDATE tasks SET url = 'equations.exponential_equations||substitution_roots_aggregate_equation' WHERE id IN (7663, 13961, 13969, 13970, 68870, 68896);
