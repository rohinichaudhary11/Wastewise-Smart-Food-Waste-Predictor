import { MenuItem, Outlet } from '../models/index.js';

export const INDIAN_VEGETARIAN_MENU = [
  ['Paneer Butter Masala', 'Paneer Specialties', 'Creamy tomato gravy with paneer', 220, 90, 'plate', 8],
  ['Shahi Paneer', 'Paneer Specialties', 'Mild royal paneer curry', 230, 95, 'plate', 8],
  ['Kadai Paneer', 'Paneer Specialties', 'Paneer with peppers and kadai spices', 220, 90, 'plate', 8],
  ['Palak Paneer', 'Paneer Specialties', 'Paneer in spinach gravy', 210, 85, 'plate', 8],
  ['Dal Makhani', 'Dal and Legumes', 'Slow-cooked black lentils', 160, 55, 'litre', 12],
  ['Dal Tadka', 'Dal and Legumes', 'Yellow lentils tempered with spices', 140, 45, 'litre', 12],
  ['Chole', 'Dal and Legumes', 'Punjabi chickpea curry', 150, 48, 'litre', 12],
  ['Rajma', 'Dal and Legumes', 'Kidney beans in tomato gravy', 155, 50, 'litre', 12],
  ['Mix Veg', 'North Indian', 'Seasonal vegetables in masala', 170, 62, 'kg', 8],
  ['Aloo Gobi', 'North Indian', 'Potato and cauliflower dry curry', 150, 48, 'kg', 8],
  ['Veg Biryani', 'Rice and Biryani', 'Fragrant rice with seasonal vegetables', 190, 70, 'kg', 10],
  ['Paneer Biryani', 'Rice and Biryani', 'Basmati rice with paneer', 230, 92, 'kg', 10],
  ['Jeera Rice', 'Rice and Biryani', 'Cumin-tempered basmati rice', 130, 42, 'kg', 10],
  ['Veg Pulao', 'Rice and Biryani', 'Light vegetable pulao', 150, 50, 'kg', 10],
  ['Tandoori Roti', 'Indian Breads', 'Whole wheat tandoor bread', 35, 12, 'piece', 4],
  ['Butter Naan', 'Indian Breads', 'Leavened bread with butter', 60, 22, 'piece', 4],
  ['Masala Dosa', 'South Indian', 'Crisp dosa with potato masala', 140, 48, 'plate', 4],
  ['Idli', 'South Indian', 'Steamed rice and lentil cakes', 80, 25, 'piece', 8],
  ['Uttapam', 'South Indian', 'Soft dosa topped with vegetables', 130, 42, 'plate', 4],
  ['Poha', 'Breakfast', 'Flattened rice with vegetables and peanuts', 90, 28, 'plate', 8],
  ['Pav Bhaji', 'Street Food', 'Spiced vegetable mash with pav', 150, 50, 'plate', 8],
  ['Samosa', 'Snacks and Starters', 'Crisp pastry with potato filling', 25, 8, 'piece', 8],
  ['Dhokla', 'Snacks and Starters', 'Steamed gram flour savoury cake', 100, 30, 'plate', 8],
  ['Chilli Paneer', 'Indo-Chinese', 'Paneer tossed in chilli sauce', 210, 82, 'plate', 8],
  ['Veg Hakka Noodles', 'Indo-Chinese', 'Wok-tossed noodles with vegetables', 180, 65, 'plate', 8],
  ['Gulab Jamun', 'Desserts and Sweets', 'Milk-solid dumplings in syrup', 90, 24, 'piece', 24],
  ['Rasmalai', 'Desserts and Sweets', 'Paneer dumplings in saffron milk', 130, 46, 'piece', 24],
  ['Kheer', 'Desserts and Sweets', 'Rice pudding with cardamom', 110, 35, 'litre', 24],
  ['Lassi', 'Beverages', 'Chilled yoghurt drink', 90, 25, 'litre', 8],
  ['Masala Chai', 'Beverages', 'Indian spiced tea', 45, 12, 'litre', 4]
].map(([name, category, description, sellingPrice, costPerUnit, unit, shelfLifeHours]) => ({
  name, category, description, cuisine: 'Indian', isVegetarian: true, sellingPrice, costPerUnit,
  unit, batchSize: unit === 'piece' ? 10 : 1, shelfLifeHours, storageCondition: shelfLifeHours <= 8 ? 'refrigerated or covered hot holding' : 'refrigerated'
}));

export async function seedMenuCatalogue() {
  const outlets = await Outlet.find({ isActive: true }).select('_id organisation').lean();
  let inserted = 0;
  for (const outlet of outlets) {
    const operations = INDIAN_VEGETARIAN_MENU.map(item => ({
      updateOne: {
        filter: { organisation: outlet.organisation, outlet: outlet._id, name: item.name },
        update: { $setOnInsert: { ...item, organisation: outlet.organisation, outlet: outlet._id } },
        upsert: true
      }
    }));
    const result = operations.length ? await MenuItem.bulkWrite(operations, { ordered: false }) : null;
    inserted += result?.upsertedCount || 0;
  }
  return { outlets: outlets.length, inserted, catalogueSize: INDIAN_VEGETARIAN_MENU.length };
}
