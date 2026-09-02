# Titanic Survival Analysis Report

## 1. Data Overview
- Total passengers: 891
- Missing values: Age had 19.87% missing, filled with median value.
- Removed columns: Name, Ticket, Cabin (textual/irrelevant).

## 2. Survival by Passenger Class
- First class survival rate: 0.63
- Second class survival rate: 0.47
- Third class survival rate: 0.24
- Higher class passengers had significantly higher survival rates.

![Pclass Survival](pclass_survival.png)

## 3. Survival by Gender
- Female survival rate: 0.74
- Male survival rate: 0.19
- Females had a much higher survival probability.

![Gender Survival](gender_survival.png)

## 4. Key Findings
- Passenger class and gender are strong predictors of survival.
- Women and first-class passengers were more likely to survive.
- These findings align with historical accounts of 'women and children first' and priority given to upper class.
