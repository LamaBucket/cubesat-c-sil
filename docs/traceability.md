# Соответствие исходной модели и C SIL

Первичен `sources/Spacecraft.xprt`; `PSU_магнтиная_разгрузка.xprt` — историческая схема с идеальным состоянием. Размер и SHA256 исходных моделей и PDF проверяются по `sources/source_manifest.csv`. Скрипт `tools/audit_sources.py` читает вложенные страницы XML и сохраняет техническую расшифровку в `build/audit/`.

| Блок Spacecraft | C файл / функция | Вход → выход | Формула и сохранённые параметры | Отличие / граница |
|---|---|---|---|---|
| k_0; Macro_16/LangBlock_1 | host/config.c, plant/plant.c | J, omega → Jomega | diag(0.143956,0.18516769,0.06121169) кг·м² | Загружается CSV; поддерживается симметричный положительно определённый J; CAD автоматически не подставляется |
| Macro_16/Macro_0 (сумма), Macro_1/LangBlock_0 (cross), LangBlock_0, Add_oper_0, kx, Integrator | plant/plant.c / derivative | omega,h,u,M → omega_dot | J⁻¹(M−u−omega×(Jomega+h)) | Совместный RK4; тест баланса в O0 и знака −u |
| Macro_19/LangBlock_0, Integrator_0 | plant/plant.c / derivative, plant_advance | q,omega → q | qdot=0.5 q⊗[0,omega], Hamilton scalar-first S→O0 | Норма истинного q восстанавливается после полного шага 1 мс; исходник отдельного нормировщика на интеграторе не имеет |
| Macro_17/LineLimit_0 | plant/plant.c / reaction_wheels | u_req → u_lim | clamp ±0.008 Н·м | Запрошенный момент остаётся отдельной диагностикой; u_lim можно восстановить по пределу, u_cmd записан после обеих защит |
| Macro_17/LangBlock_0 | plant/plant.c / reaction_wheels | u_lim,h,u_actual → u_cmd | h+0.00629 u_actual, пороги ±0.05 Н·м·с | На стадиях RK4 пересчитывается только алгебраическая защита; PD удерживается. Нет clamp(h), нет мгновенного сброса u_actual |
| Macro_17/InerсZveno1_0, Integrator_0 | plant/plant.c / derivative | u_cmd → u_actual,h | udot=(u_cmd−u)/0.00629; hdot=u | Модельная постоянная, не паспортная RW400; защита производителя не эмулируется |
| Macro_18/LangBlock_0 | core/control.c / guidance, controller | t,offset,q_hat,gyro → q_ref,omega_ref,u_req | q_nadir=[cos(nt/2),0,0,−sin(nt/2)], n=0.001106783615; Kp=[.00324,.00417,.00138], Kd=[.03455,.04444,.01469] | Новая уставка q_nadir⊗qz⊗qy⊗qx, ZYX. Скорость R(q_hat)ᵀ[0,0,−n]; производная ступени не используется. При offset=0 совпадение проверено с раскрытыми формулами XPRT |
| Macro_0/LangBlock_0 | plant/plant.c / plant_observe | orb,q,J → Mgg | 3μ/r³(r_body×Jr_body), μ=3.986004415e14 | Табличные радиальные компоненты линейно интерполируются без скрытой перенормировки в Mgg, как FromFile; в угловых метриках направления нормированы геометрически |
| Macro_20/LangBlock_0 | sensors/sensors.c / sensors_input | B_O0,q_true → B_body measurement | R(q_true)ᵀB_O0 | Явный host-адаптер reference_ideal. Ядро принимает только B_body/timestamp/valid, истинный q ему не передаётся |
| Macro_20/LangBlock_1, LineLimit_0 | core/control.c / magnetic_unloader | B_body,h telemetry,enable → m_cmd | 1e−4(h×B)/B²; B²>1e−20; ±0.2 А·м² | h ideal в адаптере; без автомата порогового включения. При invalid измерениях команда нулевая |
| Macro_20/LangBlock_2 | plant/plant.c / plant_observe | m_cmd,B_body_true → Mmag | m_actual=m_cmd; Mmag=m×B | На стадиях RK4 поле/истинный q текущие, диполь удержан. Задержек и собственного поля катушек нет |
| Macro_21/FIR, DiskrExtrapolator, GaussNoise, ValueQuant | sensors/sensors.c / sensors_step | omega_true → FIR → gyro measurement | 8×0.125 на 1 мс; новый шум/отсчёт 8 мс; σ=.0002927; квант .00010908308 рад/с | История заполнена omega0; round с половинами от нуля. Это выбранные правила стенда, точная стартовая история/округление SimInTech не подтверждены |
| Macro_22/LangBlock_1 | sensors/sensors.c / sensors_step | q_true,dtheta → q_star | normalize(q_true⊗[1,dtheta/2]); σ=[2.42407e−5,2.42407e−5,.000266648] рад | Новый кадр каждые 500 мс с абсолютного t=0; шум генерируется даже для invalid/dropout кадров |
| Macro_22/LangBlock_0, hold | sensors/sensors.c / sensors_step | omega_true,q_true,sun → physical_valid | omega²≤.00274155677808; cos(sun,+Z)≤.8290375726 | Forced dropout отдельно; invalid q_star доступен только наблюдателю для диагностики |
| Macro_22/LangBlock_2; Macro_23/And_0 | host/scheduler.c, core/adcs.c | tick,seq,new,valid → star_used | tick%500==0; valid AND new | Целый tick вместо floor(float time); sequence защищает от повторного и старого кадра |
| Macro_23/LangBlock_0 | core/mekf.c / mekf_correct | prior q,P; star → posterior q,P | e=conj(prior)⊗star; K=P(P+R)⁻¹; Joseph; reset I−.5[delta×] | SPD Cholesky solve вместо матричного деления; эквивалентная математика. Дополнительная симметризация после reset ограничивает округление, floors не добавляются |
| Macro_23/LangBlock_1; DiskrDelay_1/2 | core/mekf.c / mekf_predict, core/adcs.c | posterior,held gyro → следующий prior | dt=.001; Phi=I+Fdt+.5Fdt²; Qd=6.8539e−13 I; R=diag(5.8761e−10,5.8761e−10,7.11e−8) | Prediction вызывается после диагностики текущего t; на t=0 нет предварительного шага. Три ошибки ориентации; bias не оценивается |
| Macro_24/LangBlock_0/1 | host/logger.c, host/metrics.c | true,estimate,reference → ошибки | Полный quaternion-angle; углы камеры к команде и надиру раздельно | atan2 вместо acos для малых углов; дополнительные метрики/окна/CSV добавлены заданием |
| FromFile_0/1/2 | host/environment.c / environment_at | absolute time → radius,rhat,B,sun | original_tables: линейная интерполяция | В автономной серии analytic_demo: заданный синтетический диполь и постоянное Солнце; формулы вычисляются непосредственно, включая стадии физики. environment.csv — только sampled audit |
| TimeGraphic, ToMem, FromMem, соединения | host/logger.c, tools/*.py | диагностические сигналы → CSV/графики | SI в CSV, градусы в явно названных столбцах | Память схемы заменена явными структурами, графики — Python. Физика и фильтр в Python не дублируются |

Ранний PSU использует те же знаки динамики, защиту маховиков и закон разгрузки, но другой PD (ориентация к identity, без надирной скорости), идеальное состояние, omega0=[.2,.01,.2], h0=0. Эта ветка не подменяет основную систему с датчиками. Текущие девять опытов следуют CSV задания: сохранённые XPRT initial/duration (Spacecraft omega0=0,h0=[.049,0,0],5600 с) не объявляются началом всей новой серии.

Различия численной реализации и интерфейсов:

1. RK4 совместного физического состояния вместо неизвестной точной семантики `im_euler.dll`; explicit Euler доступен отдельно. Название DLL не доказывает неявный метод.
2. Нормировка истинного q после шага; максимальное отклонение до неё записано в метрики. Измерительные повороты также нормируют q.
3. Цифровые PD/разгрузка вызываются раз в 1 мс и удерживают команды; это новый выбор, не подтверждённая частота отправки приборных пакетов.
4. FIR стартует с начальной скорости; квантование round away-from-zero определено явно.
5. RNG SplitMix64 + Box–Muller, шесть потоков (gyro xyz, star xyz), два uniform на normal без кэша. Пары используют один seed и одинаковые базовые z; последовательности SimInTech неизвестны. Побитовая повторяемость обещана только в одной сборке/libm.
6. Магнитные алгоритм/адаптер/физика разнесены; `reference_ideal` указан в каждом metadata. Нет модели помех собственного поля, телеметрических задержек или ICD.
7. Новые offset, воздействия, checkpoint, ZOH CSV, окна и цели — из задания; это не измеренные характеристики аппаратуры.
8. Вход original_tables строго проверяется: единицы по заголовкам, положительный радиус, конечность, knot norms ±1e−6, chord norm ≥.999, полное покрытие. Радиальное направление не исправляется молча. Время среды не сбрасывается после прогрева.

Статистика всех окон считается C по 1 мс. Дополнительное окно ровно 2π/n использует последний доступный такт не позднее границы (разность <1 мс), что явно отмечено в отчёте. Это отличие дискретной метрики от интерполированной оценки ровно на дробной границе, а не утверждение, что 5680 с равно периоду.
